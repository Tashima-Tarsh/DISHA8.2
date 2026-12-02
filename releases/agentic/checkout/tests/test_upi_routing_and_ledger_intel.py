"""Tests for UPI Routing hardening, aggregate P2P limit, separated volumes, and spreadsheet validation."""
import base64
import json
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from checkout import clerk_jwt
from checkout.agentic_api import DAILY_COLLECTION_LIMIT_PAISE, _select_best_upi, digest
from checkout.agentic_app import app
from checkout.agentic_storage import (
    accounts,
    credit_events,
    daace_bank_evidence,
    devices,
    email_unassigned_credits,
    merchants,
    metadata,
    orders,
    settlement_states,
    upi_health,
)
from checkout.saas_intel_api import _build_upi_intel_payload


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _make_rs256_jwt(priv_key: rsa.RSAPrivateKey, kid: str, claims: dict) -> str:
    header = _b64u(json.dumps({"alg": "RS256", "typ": "JWT", "kid": kid}).encode())
    payload = _b64u(json.dumps(claims).encode())
    sig = priv_key.sign(f"{header}.{payload}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{payload}.{_b64u(sig)}"


def test_observed_credit_totals_include_bank_email_once_and_preserve_tenant_scope():
    engine = create_engine("sqlite://")
    metadata.create_all(engine)
    now_ts = int(time.time())
    with engine.begin() as conn:
        for i in (1, 2):
            conn.execute(merchants.insert().values(id=f"m{i}", name=f"Merchant {i}", token_hash=digest(f"key{i}")))
            conn.execute(accounts.insert().values(
                id=f"account{i}", merchant_id=f"m{i}", vpa=f"merchant{i}@bank", bank="Bank", holder=f"Merchant {i}",
                account_cipher="test", mobile_cipher="test", last4="1234", account_type="PERSONAL",
            ))
            conn.execute(email_unassigned_credits.insert().values(
                reference=f"12345678901{i}", account_id=f"account{i}", config_version="config",
                amount_minor=i * 100, message_digest=f"digest{i}", sent_at=now_ts, observed_at=now_ts,
            ))
        conn.execute(daace_bank_evidence.insert().values(
            id="evidence1", event_id="event1", account_id="account1", amount_paise=100, rrn="123456789011",
            bank_credit_timestamp=now_ts, observer_ingestion_timestamp=now_ts, evidence_digest="evidence-digest",
            created_at=now_ts,
        ))
        merchant = _build_upi_intel_payload(conn, "m1")["summary"]
        owner = _build_upi_intel_payload(conn, None)["summary"]
    assert merchant["observed_credits_paise"] == 100
    assert owner["observed_credits_paise"] == 300
    assert merchant["verified_collections_paise"] == owner["verified_collections_paise"] == 0
    engine.dispose()


def test_p2p_aggregate_limit_and_upi_intelligence(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "upi_intel.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "owner_token_hash", digest("owner-secret"), raising=False)

    priv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_key = priv_key.public_key()
    monkeypatch.setattr(clerk_jwt, "_load_jwks", lambda force=False: {"kid-1": pub_key})

    now_ts = int(time.time())
    m1_id = "1" * 32
    m2_id = "2" * 32

    with engine.begin() as conn:
        conn.execute(merchants.insert().values(id=m1_id, name="M1", token_hash=digest("m1"), email="m1@test.in"))
        conn.execute(merchants.insert().values(id=m2_id, name="M2", token_hash=digest("m2"), email="m2@test.in"))
        conn.execute(accounts.insert().values(
            id="acc1", merchant_id=m1_id, vpa="vpa1@okbank", bank="HDFC", holder="M1",
            account_cipher="enc", mobile_cipher="enc", last4="1111", account_type="PERSONAL",
        ))
        conn.execute(accounts.insert().values(
            id="acc2", merchant_id=m1_id, vpa="vpa2@okbank", bank="ICICI", holder="M1",
            account_cipher="enc", mobile_cipher="enc", last4="2222", account_type="PERSONAL",
        ))
        conn.execute(upi_health.insert().values(upi_id="vpa1@okbank", merchant_id=m1_id, daily_volume=4000000, last_daily_reset=now_ts))
        conn.execute(upi_health.insert().values(upi_id="vpa2@okbank", merchant_id=m1_id, daily_volume=2500000, last_daily_reset=now_ts))

        # 1. Pool already at 65,000 INR; routing 6,000 INR in P2P must be blocked (65k+6k > 70k aggregate cap)
        selected, reason = _select_best_upi(conn, m1_id, 600000, now_ts, mode="P2P")
        assert selected is None
        assert reason == "p2p_aggregate_daily_limit_exceeded"

        # 2. P2M is exempt from P2P aggregate cap
        selected_p2m, reason_p2m = _select_best_upi(conn, m1_id, 600000, now_ts, mode="P2M")
        assert selected_p2m is not None
        assert reason_p2m is None

        # Seed attempted vs observed vs verified
        conn.execute(devices.insert().values(
            device_id="DevUpiTest1", merchant_id=m1_id, agent_id="A1",
            public_key_pem="TEST", state="ONLINE", created=now_ts, last_heartbeat=now_ts,
        ))
        conn.execute(orders.insert().values(
            id="o1" * 24, merchant_id=m1_id, account_id="acc1", amount_minor=100000,
            created=now_ts, expires=now_ts + 120, status="PAID", mode="P2P",
        ))
        conn.execute(settlement_states.insert().values(
            order_id="o1" * 24, state="SETTLED", observed_minor=100000, updated=now_ts,
        ))
        conn.execute(orders.insert().values(
            id="o2" * 24, merchant_id=m1_id, account_id="acc2", amount_minor=50000,
            created=now_ts, expires=now_ts + 120, status="AWAITING_PAYMENT", mode="P2P",
        ))
        conn.execute(credit_events.insert().values(
            event_id="ce-1", device_id="DevUpiTest1", merchant_id=m1_id, amount_paise=100000,
            currency="INR", observation_direction="CREDIT", receiving_account_id="acc1",
            transaction_reference="998877665544", observation_timestamp=now_ts,
            created=now_ts, updated=now_ts, state="MATCHED",
        ))

    client = TestClient(app)
    try:
        m1_jwt = _make_rs256_jwt(priv_key, "kid-1", {"sub": "u1", "email": "m1@test.in", "exp": now_ts + 300})
        m2_jwt = _make_rs256_jwt(priv_key, "kid-1", {"sub": "u2", "email": "m2@test.in", "exp": now_ts + 300})
        sa_jwt = _make_rs256_jwt(priv_key, "kid-1", {"sub": "sa", "email": "nitish@thenitishkr.in", "exp": now_ts + 300})

        res1 = client.get("/api/merchant/upi-intelligence", headers={"Authorization": f"Bearer {m1_jwt}"})
        assert res1.status_code == 200
        s = res1.json()["summary"]
        assert s["attempted_volume_paise"] == 150000
        assert s["observed_credits_paise"] == 100000
        assert s["pending_verification_paise"] == 50000
        assert s["verified_collections_paise"] == 100000
        assert s["p2p_daily_limit_paise"] == DAILY_COLLECTION_LIMIT_PAISE

        # Tenant isolation: M2 sees 0 accounts
        res2 = client.get("/api/merchant/upi-intelligence", headers={"Authorization": f"Bearer {m2_jwt}"})
        assert res2.status_code == 200
        assert len(res2.json()["accounts"]) == 0

        # Superadmin endpoint rejects merchant (403), accepts superadmin (200)
        assert client.get("/api/superadmin/upi-intelligence", headers={"Authorization": f"Bearer {m1_jwt}"}).status_code == 403
        assert client.get("/api/superadmin/upi-intelligence", headers={"Authorization": f"Bearer {sa_jwt}"}).status_code == 200

        # CSV validation rejects P2P with MCC
        bad_csv = b"upi_id,mode,mcc\nmerchant@okbank,P2P,5411\n"
        val_res = client.post(
            "/api/merchant/accounts/validate-sheet",
            headers={"Authorization": f"Bearer {m1_jwt}"},
            files={"file": ("accounts.csv", bad_csv, "text/csv")},
        )
        assert val_res.status_code == 422
    finally:
        engine.dispose()
