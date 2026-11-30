"""DAACE collection engine tests.

Covers exclusive receiving-resource ownership, rolling capacity control,
DAACE identity/lifecycle, browser signals, deterministic bank-evidence
matching, certification, and VPA reuse after closure.
"""
import hashlib
import os
import secrets
import time
import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text

from checkout import agentic_daace
from checkout.agentic_app import app
from checkout.agentic_storage import (
    accounts,
    daace_bank_evidence,
    daace_instances,
    merchants,
    metadata,
)


@pytest.fixture
def daace_setup(tmp_path):
    url = os.environ.get("AGENTIC_DATABASE_URL")
    admin = None
    schema = None
    if url:
        if url.startswith(("postgres://", "postgresql://")):
            url = "postgresql+psycopg://" + url.split("://", 1)[1]
        admin = create_engine(url, pool_pre_ping=True)
        schema = "daace_test_" + secrets.token_hex(8)
        with admin.begin() as conn:
            conn.execute(text("CREATE SCHEMA " + schema))
        engine = create_engine(url, pool_pre_ping=True, connect_args={"options": "-csearch_path=" + schema})
    else:
        engine = create_engine("sqlite:///" + str(tmp_path / "daace.db"))
    try:
        metadata.create_all(engine)
        m_id, acc_id = "a"*32, "b"*32
        with engine.begin() as conn:
            conn.execute(merchants.insert().values(id=m_id, name="Test Merchant", token_hash="x"))
            conn.execute(accounts.insert().values(id=acc_id, merchant_id=m_id,
                vpa="merchant@okbank", bank="HDFC", holder="Test Merchant", account_cipher="enc",
                mobile_cipher="enc", last4="1234", account_type="MERCHANT"))
        yield engine, m_id, acc_id, int(time.time())
    finally:
        engine.dispose()
        if admin:
            with admin.begin() as conn:
                conn.execute(text("DROP SCHEMA " + schema + " CASCADE"))
            admin.dispose()


def _complete_collection(engine, m_id, acc_id, amount_paise, base_ts, event_id, rrn):
    """Create, copy, observe, match, certify and close one DAACE cycle.

    base_ts is an in-the-past Unix timestamp used for copy/credit times so all
    evidence falls inside the rolling 24h window and before now().
    """
    with engine.begin() as conn:
        d = agentic_daace.create_daace(
            conn, merchant_id=m_id, account_id=acc_id, amount_paise=amount_paise,
        )
        agentic_daace.record_signal(conn, daace_id=d["id"], event="copy_successful")
        # Pin the copy time to base_ts so bank credit lands inside the window.
        conn.execute(
            daace_instances.update().where(daace_instances.c.id == d["id"]).values(
                created_at=base_ts, first_copy_at=base_ts,
                observation_window_ends_at=base_ts + 120,
                updated_at=base_ts,
            )
        )
        agentic_daace.ingest_bank_evidence(
            conn, event_id=event_id, account_id=acc_id, amount_paise=amount_paise,
            currency="INR", rrn=rrn,
            bank_credit_timestamp=base_ts + 30,
            observer_ingestion_timestamp=base_ts + 35,
            evidence_digest="d" * 64,
        )
        ev_row = conn.execute(select(daace_bank_evidence).where(daace_bank_evidence.c.event_id==event_id)).mappings().one()
        assert agentic_daace.attempt_deterministic_match(conn, ev_row["id"]) is not None
        agentic_daace.close_daace(conn, daace_id=d["id"], terminal_state="CLOSED")
        return d


def test_daace_create_and_exclusive_ownership(daace_setup, monkeypatch):
    engine, m_id, acc_id, now_ts = daace_setup
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    with engine.begin() as conn:
        d1 = agentic_daace.create_daace(
            conn, merchant_id=m_id, account_id=acc_id, amount_paise=50000,
        )
    assert d1["state"] == "RESERVED"
    assert d1["public_identity"].startswith("DISHA-")
    assert len(d1["public_identity"]) == len("DISHA-") + 12
    assert d1["receiving_vpa"] == "merchant@okbank"

    with engine.connect() as conn:
        assert agentic_daace.active_owner(conn, acc_id) == d1["id"]
        cap = agentic_daace.get_capacity(conn, acc_id)
        assert cap["exclusive_owner"] == d1["id"]
        assert cap["available_capacity_paise"] == 7000000 - 50000

    # Concurrent ownership of the same receiving resource is rejected.
    try:
        with engine.begin() as conn:
            agentic_daace.create_daace(
                conn, merchant_id=m_id, account_id=acc_id, amount_paise=10000,
            )
        raise AssertionError("Expected ResourceBusy for concurrent ownership")
    except agentic_daace.ResourceBusy:
        pass


def test_daace_capacity_control(daace_setup, monkeypatch):
    engine, m_id, acc_id, now_ts = daace_setup
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    # Complete sequential collections totaling the ₹70,000 rolling cap.
    base_ts = now_ts - 1000
    for i in range(14):
        _complete_collection(
            engine, m_id, acc_id, 500000, base_ts + i,
            "%064x" % (i+1), "%012d" % (i+1),
        )

    with engine.connect() as conn:
        cap = agentic_daace.get_capacity(conn, acc_id)
        assert cap["collected_paise"] == 7000000
        assert cap["available_capacity_paise"] == 0
        assert cap["can_accept"] is False

    # A new request above the remaining capacity is rejected.
    try:
        with engine.begin() as conn:
            agentic_daace.create_daace(
                conn, merchant_id=m_id, account_id=acc_id, amount_paise=10000,
            )
        raise AssertionError("Expected CapacityExceeded")
    except agentic_daace.CapacityExceeded:
        pass


def test_daace_signal_starts_observation(daace_setup, monkeypatch):
    engine, m_id, acc_id, now_ts = daace_setup
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    with engine.begin() as conn:
        d = agentic_daace.create_daace(
            conn, merchant_id=m_id, account_id=acc_id, amount_paise=50000,
        )
    with engine.begin() as conn:
        sig = agentic_daace.record_signal(
            conn, daace_id=d["id"], event="copy_successful",
        )
    with engine.connect() as conn:
        inst = agentic_daace.get_daace(conn, d["id"])
        assert inst["state"] == "COPIED"
        assert inst["first_copy_at"] is not None
        assert inst["observation_window_ends_at"] == inst["first_copy_at"] + 120
    assert sig["event"] == "copy_successful"

    # Repeated copy does not restart the timer.
    with engine.connect() as conn:
        first_ends = agentic_daace.get_daace(conn, d["id"])["observation_window_ends_at"]
    with engine.begin() as conn:
        agentic_daace.record_signal(
            conn, daace_id=d["id"], event="copy_successful",
        )
    with engine.connect() as conn:
        inst2 = agentic_daace.get_daace(conn, d["id"])
        assert inst2["observation_window_ends_at"] == first_ends


def test_daace_deterministic_match_and_certify(daace_setup, monkeypatch):
    engine, m_id, acc_id, now_ts = daace_setup
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    copy_time = now_ts - 60
    credit_time = copy_time + 30

    with engine.begin() as conn:
        d = agentic_daace.create_daace(
            conn, merchant_id=m_id, account_id=acc_id, amount_paise=50000,
        )
        agentic_daace.record_signal(
            conn, daace_id=d["id"], event="copy_successful",
        )
        agentic_daace.start_observation(conn, d["id"])
        conn.execute(daace_instances.update().where(daace_instances.c.id==d["id"]).values(created_at=copy_time,first_copy_at=copy_time,observation_window_ends_at=copy_time+120))
        agentic_daace.ingest_bank_evidence(
            conn, event_id="e" * 64, account_id=acc_id, amount_paise=50000,
            currency="INR", rrn="123456789012",
            bank_credit_timestamp=credit_time,
            observer_ingestion_timestamp=credit_time + 5,
            evidence_digest="d" * 64,
        )
        ev_row = conn.execute(select(daace_bank_evidence)).mappings().first()
        match = agentic_daace.attempt_deterministic_match(conn, ev_row["id"])

    assert match is not None
    assert match["match_type"] == "deterministic"
    assert match["rrn"] == "123456789012"
    assert match["amount_paise"] == 50000

    with engine.connect() as conn:
        inst = agentic_daace.get_daace(conn, d["id"])
        assert inst["state"] == "CREDIT_MATCHED"
        assert inst["bank_rrn"] == "123456789012"
        assert inst["amount_matched"] is True

    # No KMS key means no certificate, even for a real matched observation.
    monkeypatch.delenv("AGENTIC_KMS_KEY_ID", raising=False)
    with pytest.raises(agentic_daace.DaaceError, match="KMS signing key"):
        with engine.begin() as conn:
            agentic_daace.certify_daace(conn, daace_id=d["id"], signature="untrusted", key_id="untrusted")
    with engine.begin() as conn:
        inst = agentic_daace.get_daace(conn, d["id"])
        assert inst["certificate_id"] is None
        agentic_daace.close_daace(conn, daace_id=d["id"])
    with engine.connect() as conn:
        inst = agentic_daace.get_daace(conn, d["id"])
        assert inst["state"] == "CLOSED" and inst["terminal"]
        assert inst["bank_rrn"] == "123456789012"
        assert agentic_daace.active_owner(conn, acc_id) is None


def test_daace_vpa_reuse_after_close(daace_setup, monkeypatch):
    engine, m_id, acc_id, now_ts = daace_setup
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    _complete_collection(
        engine, m_id, acc_id, 50000, now_ts-100,
        "e1" + "0" * 62, "111111111111",
    )

    # VPA released after closure.
    with engine.connect() as conn:
        assert agentic_daace.active_owner(conn, acc_id) is None

    # A brand-new DAACE acquires the same receiving VPA.
    with engine.begin() as conn:
        d2 = agentic_daace.create_daace(
            conn, merchant_id=m_id, account_id=acc_id, amount_paise=20000,
        )
    assert d2["receiving_vpa"] == "merchant@okbank"
    assert d2["id"] is not None
    with engine.connect() as conn:
        assert agentic_daace.active_owner(conn, acc_id) == d2["id"]


def test_daace_rrn_consumed_once(daace_setup, monkeypatch):
    engine, m_id, acc_id, now_ts = daace_setup
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    with engine.begin() as conn:
        d = agentic_daace.create_daace(
            conn, merchant_id=m_id, account_id=acc_id, amount_paise=50000,
        )
        agentic_daace.record_signal(
            conn, daace_id=d["id"], event="copy_successful",
        )
        agentic_daace.start_observation(conn, d["id"])
        agentic_daace.ingest_bank_evidence(
            conn, event_id="ea" + "0" * 62, account_id=acc_id, amount_paise=50000,
            currency="INR", rrn="222222222222",
            bank_credit_timestamp=agentic_daace.get_daace(conn,d["id"])["first_copy_at"],
            observer_ingestion_timestamp=agentic_daace.now(),
            evidence_digest="d" * 64,
        )
        ev_row = conn.execute(select(daace_bank_evidence)).mappings().first()
        m1 = agentic_daace.attempt_deterministic_match(conn, ev_row["id"])

    assert m1 is not None
    with engine.connect() as conn:
        ev = conn.execute(select(daace_bank_evidence)).mappings().first()
        assert ev["consumed"] is True
        assert ev["matched_daace_id"] == d["id"]
    evidence_id = ev["id"]

    # Re-attempting the same consumed evidence returns no new match.
    with engine.begin() as conn:
        m2 = agentic_daace.attempt_deterministic_match(conn, evidence_id)
    assert m2 is None


def test_daace_timeout_reaper(daace_setup, monkeypatch):
    engine, m_id, acc_id, now_ts = daace_setup
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    with engine.begin() as conn:
        d = agentic_daace.create_daace(
            conn, merchant_id=m_id, account_id=acc_id, amount_paise=50000,
        )
        agentic_daace.record_signal(
            conn, daace_id=d["id"], event="copy_successful",
        )
        agentic_daace.start_observation(conn, d["id"])

    # Push the observation window into the past.
    past = now_ts - 200
    with engine.begin() as conn:
        conn.execute(
            daace_instances.update().where(daace_instances.c.id == d["id"]).values(
                observation_window_ends_at=past,
            )
        )
    with engine.begin() as conn:
        results = agentic_daace.expire_timeouts(conn, now_ts=now_ts)
    assert len(results) == 1
    with engine.connect() as conn:
        inst = agentic_daace.get_daace(conn, d["id"])
        assert inst["state"] == "TIMEOUT"
        assert inst["terminal"] is True
        assert agentic_daace.active_owner(conn, acc_id) is None


def test_daace_api_collection_endpoint(daace_setup, monkeypatch):
    engine, m_id, acc_id, now_ts = daace_setup
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    # Development env so POST routes skip the production entitlement check.
    monkeypatch.setenv("DISHA_ENV", "development")
    client = TestClient(app)

    token = "merchant-token-12345678901234567890"
    app.state.owner_token_hash = hashlib.sha256(b"owner").hexdigest()
    with engine.begin() as conn:
        conn.execute(merchants.update().where(merchants.c.id == m_id).values(
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
        ))

    headers = {"Authorization": f"Bearer {token}"}

    r = client.post("/api/daace/collection", json={
        "account_id": acc_id, "amount_minor": 50000, "currency": "INR",
    }, headers=headers)
    assert r.status_code == 201, r.text
    body = r.json()
    daace_id = body["id"]
    assert body["public_identity"].startswith("DISHA-")
    assert body["state"] == "RESERVED"

    r = client.get(f"/api/daace/{daace_id}")
    assert r.status_code == 200
    assert r.json()["id"] == daace_id

    r = client.post(f"/api/daace/{daace_id}/signal", json={
        "event": "copy_successful",
    }, headers=headers)
    assert r.status_code == 202

    r = client.get(f"/api/daace/capacity/{acc_id}", headers=headers)
    assert r.status_code == 200
    assert r.json()["exclusive_owner"] == daace_id
