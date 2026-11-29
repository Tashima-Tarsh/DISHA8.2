"""Tests for Agentic Pay 3D Checkout Stage 1-4 backend contracts (WebAuthn, integrity, UTR)."""
import hashlib
import time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from checkout.agentic_api import digest
from checkout.agentic_app import app
from checkout.agentic_storage import (
    accounts,
    amount_reservations,
    credit_events,
    devices,
    evidence_consumption,
    merchants,
    metadata,
    orders,
    settlement_states,
)


def test_checkout_integrity_gate_and_verified_utr(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "checkout3d.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    now_ts = int(time.time())
    m_id = "m" * 32
    acc_id = "a" * 32
    ord_id = "f" * 48
    dev_id = "Device3DTest01"

    with engine.begin() as conn:
        conn.execute(merchants.insert().values(id=m_id, name="Test Merchant", token_hash=digest("m-tok")))
        conn.execute(accounts.insert().values(
            id=acc_id, merchant_id=m_id, vpa="merchant@okbank", bank="HDFC",
            holder="Test Merchant", account_cipher="enc", mobile_cipher="enc",
            last4="1234", account_type="MERCHANT",
        ))
        conn.execute(devices.insert().values(
            device_id=dev_id, merchant_id=m_id, agent_id="AGENT-1",
            public_key_pem="TEST", state="ONLINE", created=now_ts, last_heartbeat=now_ts,
        ))
        conn.execute(orders.insert().values(
            id=ord_id, merchant_id=m_id, account_id=acc_id, amount_minor=250000,
            created=now_ts, expires=now_ts + 120, status="AWAITING_PAYMENT", mode="P2M",
        ))
        conn.execute(amount_reservations.insert().values(
            order_id=ord_id, account_id=acc_id, payable_minor=250000,
        ))

    client = TestClient(app)
    try:
        # 1. Challenge issued for open checkout
        ch = client.post(f"/api/checkout/{ord_id}/webauthn-challenge")
        assert ch.status_code == 200
        assert len(ch.json()["challenge"]) >= 32

        # 2. Rooted device rejected fail-closed (403)
        rooted = client.post(
            f"/api/checkout/{ord_id}/device-integrity",
            json={"rooted": True, "compromised": False, "webauthn_verified": True},
        )
        assert rooted.status_code == 403

        # 3. Unverified WebAuthn rejected fail-closed (403)
        unver = client.post(
            f"/api/checkout/{ord_id}/device-integrity",
            json={"rooted": False, "compromised": False, "webauthn_verified": False},
        )
        assert unver.status_code == 403

        # 4. Clean + WebAuthn verified passes
        ok = client.post(
            f"/api/checkout/{ord_id}/device-integrity",
            json={"rooted": False, "compromised": False, "webauthn_verified": True, "platform": "android"},
        )
        assert ok.status_code == 200
        assert ok.json()["verified"] is True

        # 5. Before settlement, UTR is NOT exposed
        pre = client.get(f"/api/checkout/{ord_id}")
        assert pre.status_code == 200
        assert "utr" not in pre.json()

        # 6. After credit event + settlement, actual UTR is returned
        with engine.begin() as conn:
            conn.execute(credit_events.insert().values(
                event_id="evt-1", device_id=dev_id, merchant_id=m_id,
                amount_paise=250000, currency="INR", observation_direction="CREDIT",
                receiving_account_id=acc_id, transaction_reference="432198765432",
                observation_timestamp=now_ts, created=now_ts, updated=now_ts, state="MATCHED",
            ))
            conn.execute(orders.update().where(orders.c.id == ord_id).values(status="PAID"))
            conn.execute(evidence_consumption.insert().values(
                reference_namespace="upi",
                reference_digest=hashlib.sha256(b"432198765432").hexdigest(),
                order_id=ord_id,
                created=now_ts,
            ))
            conn.execute(settlement_states.insert().values(
                order_id=ord_id, state="SETTLED", observed_minor=250000, updated=now_ts,
            ))

        post = client.get(f"/api/checkout/{ord_id}")
        assert post.status_code == 200
        assert post.json()["status"] == "PAID"
        assert post.json()["utr"] == "432198765432"
    finally:
        engine.dispose()
