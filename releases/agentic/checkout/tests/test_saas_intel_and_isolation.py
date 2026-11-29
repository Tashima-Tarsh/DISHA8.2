"""Tests for Phase 2 SaaS overview, double-entry ledger math, and strict tenant isolation."""
import base64
import json
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from checkout import clerk_jwt
from checkout.agentic_api import digest
from checkout.agentic_app import app
from checkout.agentic_storage import merchants, metadata, orders, settlement_states


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _make_rs256_jwt(priv_key: rsa.RSAPrivateKey, kid: str, claims: dict) -> str:
    header = _b64u(json.dumps({"alg": "RS256", "typ": "JWT", "kid": kid}).encode())
    payload = _b64u(json.dumps(claims).encode())
    sig = priv_key.sign(f"{header}.{payload}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{payload}.{_b64u(sig)}"


def test_tenant_isolation_ledger_and_superadmin_rbac(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "saas_intel.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "owner_token_hash", digest("owner-secret-token"), raising=False)

    priv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_key = priv_key.public_key()
    monkeypatch.setattr(clerk_jwt, "_load_jwks", lambda force=False: {"kid-1": pub_key})

    now_ts = int(time.time())
    with engine.begin() as conn:
        conn.execute(merchants.insert().values(
            id="m1" * 16, name="Merchant One", token_hash=digest("m1-tok"), email="m1@example.in"
        ))
        conn.execute(merchants.insert().values(
            id="m2" * 16, name="Merchant Two", token_hash=digest("m2-tok"), email="m2@example.in"
        ))
        conn.execute(orders.insert().values(
            id="a" * 48, merchant_id="m1" * 16, account_id="acc1", amount_minor=150000,
            created=now_ts - 60, expires=now_ts + 60, status="AWAITING_PAYMENT", mode="P2P"
        ))
        conn.execute(settlement_states.insert().values(
            order_id="a" * 48, state="VERIFIED", observed_minor=150000, updated=now_ts
        ))
        conn.execute(orders.insert().values(
            id="b" * 48, merchant_id="m2" * 16, account_id="acc2", amount_minor=990000,
            created=now_ts - 30, expires=now_ts + 90, status="AWAITING_PAYMENT", mode="P2M"
        ))

    client = TestClient(app)
    try:
        m1_jwt = _make_rs256_jwt(priv_key, "kid-1", {"sub": "u1", "email": "m1@example.in", "exp": now_ts + 300})
        m2_jwt = _make_rs256_jwt(priv_key, "kid-1", {"sub": "u2", "email": "m2@example.in", "exp": now_ts + 300})
        admin_jwt = _make_rs256_jwt(priv_key, "kid-1", {"sub": "ua", "email": "nitish@thenitishkr.in", "exp": now_ts + 300})

        # Merchant 1 overview only sees Merchant 1's ₹1,500.00 (150000 paise)
        ov1 = client.get("/api/merchant/overview", headers={"Authorization": f"Bearer {m1_jwt}"})
        assert ov1.status_code == 200, ov1.text
        assert ov1.json()["total_collections_paise"] == 150000
        assert ov1.json()["verified_payments"] == 1

        # Merchant 2 ledger does NOT see Merchant 1's order
        led2 = client.get("/api/merchant/ledger", headers={"Authorization": f"Bearer {m2_jwt}"})
        assert led2.status_code == 200, led2.text
        assert len(led2.json()["entries"]) == 1
        assert led2.json()["entries"][0]["order_id"] == "b" * 48
        assert led2.json()["closing_balance_paise"] == 0

        # Merchant 1 cannot access Super Admin endpoints (403)
        assert client.get("/api/superadmin/n8n/workflows", headers={"Authorization": f"Bearer {m1_jwt}"}).status_code == 403
        assert client.get("/api/superadmin/api-telemetry", headers={"Authorization": f"Bearer {m1_jwt}"}).status_code == 403

        # Super Admin can access telemetry and n8n status
        tel = client.get("/api/superadmin/api-telemetry", headers={"Authorization": f"Bearer {admin_jwt}"})
        assert tel.status_code == 200
        assert tel.json()["endpoint_count"] >= 40
    finally:
        engine.dispose()
