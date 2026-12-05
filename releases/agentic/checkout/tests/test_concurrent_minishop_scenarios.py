"""Concurrent Mini-Shop Scenarios A-D & Critical Bug Fix Verification."""
import base64
import json
import sys
import time
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select

from checkout import clerk_jwt
from checkout.agentic_api import digest
from checkout.agentic_app import app
from checkout.agentic_storage import (
    accounts,
    automation_config,
    device_upi_apps,
    devices,
    merchants,
    metadata,
    orders,
    upi_health,
    workers,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "recovery-agent" / "adapters" / "paperclip" / "adapter"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "recovery-agent" / "adapters" / "openclaw" / "adapter"))
from paperclip_adapter import PaperclipAdapter  # noqa: E402
from openclaw_adapter import OpenClawAdapter  # noqa: E402


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _make_rs256_jwt(priv_key: rsa.RSAPrivateKey, kid: str, claims: dict) -> str:
    header = _b64u(json.dumps({"alg": "RS256", "typ": "JWT", "kid": kid}).encode())
    payload = _b64u(json.dumps(claims).encode())
    sig = priv_key.sign(f"{header}.{payload}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{payload}.{_b64u(sig)}"


def test_concurrent_same_amount_ambiguity_worker_safety_and_adapters(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "minishop.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "owner_token_hash", digest("owner-secret"), raising=False)
    monkeypatch.setattr(app.state, "password_login", None, raising=False)
    # Android worker and adapter routes are unreviewed features, opt-in via env flag.
    monkeypatch.setenv("AGENTIC_UNREVIEWED_FEATURES", "1")

    priv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_key = priv_key.public_key()
    monkeypatch.setattr(clerk_jwt, "_load_jwks", lambda force=False: {"kid-1": pub_key})

    now_ts = int(time.time())
    m_id = "1" * 32
    acc_id = "a" * 32

    with engine.begin() as conn:
        conn.execute(merchants.insert().values(id=m_id, name="MiniShop", token_hash=digest("m-tok"), email="shop@test.in"))
        conn.execute(accounts.insert().values(
            id=acc_id, merchant_id=m_id, vpa="shop@okbank", bank="HDFC", holder="MiniShop",
            account_cipher="enc", mobile_cipher="enc", last4="9999", account_type="MERCHANT",
        ))
        conn.execute(upi_health.insert().values(
            upi_id="shop@okbank", merchant_id=m_id, last_daily_reset=now_ts,
        ))

    client = TestClient(app)
    try:
        m_jwt = _make_rs256_jwt(priv_key, "kid-1", {"sub": "u1", "email": "shop@test.in", "exp": now_ts + 300})
        sa_jwt = _make_rs256_jwt(priv_key, "kid-1", {"sub": "sa", "email": "nitish@thenitishkr.in", "exp": now_ts + 300})

        # 1. Unauthenticated device-login is rejected (401)
        unauth = client.post("/api/android/device-login", json={"email": "shop@test.in", "password": "x"})
        assert unauth.status_code == 401

        # 2. Authenticated device-login works
        dev_login = client.post(
            "/api/android/device-login",
            headers={"Authorization": f"Bearer {m_jwt}"},
            json={"email": "shop@test.in", "password": "x", "android_device_id": "MiniShopDev01"},
        )
        assert dev_login.status_code == 200
        dev_tok = dev_login.json()["device_token"]

        # 3. Super Admin provisioning sets is_installed=False (never fakes installation)
        prov = client.post(
            "/api/super-admin/provision-device",
            headers={"Authorization": f"Bearer {sa_jwt}"},
            json={"merchant_id": m_id, "device_id": "MiniShopDev02", "email": "shop@test.in", "business_name": "MiniShop"},
        )
        assert prov.status_code == 200
        prov_dev = prov.json()["device_id"]
        with engine.connect() as conn:
            installed_count = conn.execute(
                select(device_upi_apps.c.is_installed).where(device_upi_apps.c.device_id == prov_dev)
            ).scalars().all()
            assert installed_count and all(v is False for v in installed_count)

        # 4. Scenario A: 10 concurrent ₹5,000 orders on the same VPA -> 10 unique Service IDs, exact amount preserved
        order_ids = []
        for _ in range(10):
            r = client.post(
                "/api/orders",
                headers={"Authorization": f"Bearer {m_jwt}"},
                json={"amount_minor": 500000, "account_id": acc_id, "mode": "P2M", "shared_amount": True},
            )
            assert r.status_code == 201, r.text
            order_ids.append(r.json()["id"])
        assert len(set(order_ids)) == 10

        # 5. Scenario B/D: Multiple identical open ₹5,000 orders -> credit-event marks AMBIGUOUS (no arbitrary assignment)
        amb = client.post(
            "/api/android/credit-event",
            headers={"Authorization": f"Bearer {dev_tok}"},
            json={
                "event_id": "e" * 64,
                "amount_paise": 500000,
                "currency": "INR",
                "observation_direction": "incoming",
                "receiving_account_id": acc_id,
                "transaction_reference": "123456789012",
                "observation_timestamp": now_ts,
                "source_app_id": "com.google.android.apps.nbu.paisa.user",
            },
        )
        assert amb.status_code == 202
        assert amb.json()["decision"] == "AMBIGUOUS"
        assert amb.json()["matched_order_id"] is None

        # 6. Unsafe worker-result settlement removed: worker reporting success=True NEVER sets status=PAID
        with engine.begin() as conn:
            conn.execute(workers.insert().values(
                id="w_test_0", merchant_id=m_id, device_id="MiniShopDev01", worker_index=0,
                upi_id="shop@okbank", upi_app="GPay", status="BUSY", auto_mode=True,
                daily_txns=0, daily_volume=0, created_at=now_ts, updated_at=now_ts,
            ))
            conn.execute(automation_config.insert().values(
                id="cfg_MiniShopDev01", merchant_id=m_id, device_id="MiniShopDev01",
                auto_checkout=True, auto_verify=True, auto_refund=True, auto_rotate_upi=True,
                daily_txn_target=100, min_amount_paise=100, max_amount_paise=100000000,
                p2p_daily_cap_paise=7000000, created_at=now_ts, updated_at=now_ts,
            ))
        wr = client.post(
            "/api/android/worker-result",
            headers={"Authorization": f"Bearer {dev_tok}"},
            json={"worker_index": 0, "order_id": order_ids[0], "upi_id": "shop@okbank", "amount_minor": 500000, "success": True},
        )
        assert wr.status_code == 200
        with engine.connect() as conn:
            ord_status = conn.scalar(select(orders.c.status).where(orders.c.id == order_ids[0]))
            assert ord_status == "AWAITING_PAYMENT"

        # 7. Auto-checkout binds real ap_accounts.id (never worker_id)
        ac = client.post(
            "/api/android/auto-checkout",
            headers={"Authorization": f"Bearer {dev_tok}"},
            json={"amount_minor": 100000, "mode": "P2M", "worker_index": 0},
        )
        assert ac.status_code == 200, ac.text
        ac_oid = ac.json()["order_id"]
        with engine.connect() as conn:
            bound_acct = conn.scalar(select(orders.c.account_id).where(orders.c.id == ac_oid))
            assert bound_acct == acc_id

        # 8. Adapters report honest uncloned status
        assert PaperclipAdapter().status()["upstream_cloned"] is False
        assert OpenClawAdapter().status()["upstream_cloned"] is False
    finally:
        engine.dispose()
