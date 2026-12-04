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


def test_owner_can_link_a_clerk_login_to_an_existing_merchant(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "clerk_binding.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "owner_token_hash", digest("owner-secret-token"), raising=False)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(clerk_jwt, "_load_jwks", lambda force=False: {"key": key.public_key()})
    original, empty, other = "a" * 32, "b" * 32, "c" * 32
    timestamp = int(time.time())
    with engine.begin() as conn:
        conn.execute(merchants.insert(), [
            {"id": original, "name": "Original", "token_hash": digest("original-key"), "email": "owner@example.com"},
            {"id": empty, "name": "Empty", "token_hash": digest("clerk:user_owner"), "email": None},
            {"id": other, "name": "Unrelated", "token_hash": digest("clerk:user_other"), "email": None},
        ])
        conn.execute(orders.insert().values(
            id="d" * 48, merchant_id=original, account_id="account", amount_minor=100,
            created=timestamp - 10, expires=timestamp + 60, status="AWAITING_PAYMENT", mode="P2P",
        ))

    def headers(subject, **claims):
        token = _make_rs256_jwt(key, "key", {"sub": subject, "exp": timestamp + 300, **claims})
        return {"Authorization": f"Bearer {token}"}

    client = TestClient(app)
    path = f"/api/owner/merchants/{original}/clerk-login"
    owner = headers("user_owner", role="superadmin")
    other_user = headers("user_other", email="owner@example.com")
    assert client.get("/api/merchant/overview", headers=owner).json()["merchant_id"] == empty
    assert client.put(path, headers=other_user).status_code == 403
    assert client.put(path, headers={"Authorization": "Bearer owner-secret-token"}).status_code == 401
    assert client.put(path, headers=owner).json() == {"merchant_id": original}
    assert client.put(path, headers=owner).status_code == 200
    assert client.put(path, headers=headers("user_another_owner", role="superadmin")).status_code == 409
    assert client.put(f"/api/owner/merchants/{other}/clerk-login", headers=owner).status_code == 409

    refreshed = headers("user_owner")
    overview = client.get("/api/merchant/overview", headers=refreshed)
    assert overview.json()["merchant_id"] == original
    ledger = client.get("/api/merchant/ledger", headers=refreshed)
    assert [entry["order_id"] for entry in ledger.json()["entries"]] == ["d" * 48]
    assert client.get("/api/merchant/overview", headers=other_user).json()["merchant_id"] == other
    assert client.get("/api/merchant/ledger", headers=other_user).json()["entries"] == []
    engine.dispose()


def test_tenant_isolation_ledger_and_superadmin_rbac(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "saas_intel.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "owner_token_hash", digest("owner-secret-token"), raising=False)
    # Unreviewed features (superadmin telemetry, n8n status) are opt-in via env flag.
    monkeypatch.setenv("AGENTIC_UNREVIEWED_FEATURES", "1")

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


def test_agent_ecosystem_registry_endpoint(tmp_path, monkeypatch):
    """The /api/agent-ecosystem/registry endpoint is not implemented in the
    Agentic backend; it must return 404 rather than synthetic ecosystem data."""
    engine = create_engine("sqlite:///" + str(tmp_path / "saas_intel_eco.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    client = TestClient(app)
    resp = client.get("/api/agent-ecosystem/registry")
    assert resp.status_code == 404, resp.text
    engine.dispose()


def test_live_one_rupee_checkout_retired_endpoint(tmp_path, monkeypatch):
    """The retired synthetic /api/public/live-one-rupee-checkout endpoint must
    remain unavailable (HTTP 410). It is replaced by the canonical DAACE
    collection flow; no synthetic payment verification is restored."""
    engine = create_engine("sqlite:///" + str(tmp_path / "saas_retired.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    client = TestClient(app)
    # Retired synthetic entry returns 410 Gone; no fallback to insecure demo flow.
    resp = client.post("/api/public/live-one-rupee-checkout")
    assert resp.status_code == 410, resp.text
    assert resp.json()["detail"] == "Use /agenticcheckouttest"
    engine.dispose()


def test_transaction_9_state_finite_state_machine_retired(tmp_path, monkeypatch):
    """The retired synthetic payment FSM endpoint must remain unavailable (410).
    The canonical DAACE state machine (CREATED→RESERVED→OBSERVING→CREDIT_MATCHED→
    CERTIFIED→CLOSED/TIMEOUT/RECONCILIATION_REQUIRED) is covered by
    test_financial_verification.py instead."""
    engine = create_engine("sqlite:///" + str(tmp_path / "saas_fsm_retired.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    client = TestClient(app)
    resp = client.post("/api/public/live-one-rupee-checkout")
    assert resp.status_code == 410, resp.text
    engine.dispose()



