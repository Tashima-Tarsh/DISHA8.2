"""DAACE collection engine tests.

Covers exclusive receiving-resource ownership, rolling capacity control,
DAACE identity/lifecycle, browser signals, deterministic bank-evidence
matching, certification, and VPA reuse after closure.
"""
import hashlib
import os
import time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select

from checkout import agentic_daace
from checkout.agentic_app import app
from checkout.agentic_storage import (
    accounts,
    daace_bank_evidence,
    daace_instances,
    merchants,
    metadata,
)


def _engine(tmp_path):
    url = os.environ.get("AGENTIC_DATABASE_URL")
    if url:
        if url.startswith(("postgres://", "postgresql://")):
            url = "postgresql+psycopg://" + url.split("://", 1)[1]
        return create_engine(url, pool_pre_ping=True)
    return create_engine("sqlite:///" + str(tmp_path / "daace.db"))


def _setup(tmp_path):
    engine = _engine(tmp_path)
    metadata.create_all(engine)
    now_ts = int(time.time())
    m_id = "m" * 32
    acc_id = "a" * 32
    with engine.begin() as conn:
        conn.execute(merchants.insert().values(id=m_id, name="Test Merchant", token_hash="x"))
        conn.execute(accounts.insert().values(
            id=acc_id, merchant_id=m_id, vpa="merchant@okbank", bank="HDFC",
            holder="Test Merchant", account_cipher="enc", mobile_cipher="enc",
            last4="1234", account_type="MERCHANT",
        ))
    return engine, m_id, acc_id, now_ts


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
                first_copy_at=base_ts,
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
        ev_row = conn.execute(select(daace_bank_evidence)).mappings().first()
        agentic_daace.attempt_deterministic_match(conn, ev_row["id"])
        agentic_daace.certify_daace(
            conn, daace_id=d["id"], signature="sig", key_id="kms-1",
        )
        agentic_daace.close_daace(conn, daace_id=d["id"], terminal_state="CLOSED")
        return d


def test_daace_create_and_exclusive_ownership(tmp_path, monkeypatch):
    engine, m_id, acc_id, now_ts = _setup(tmp_path)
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


def test_daace_capacity_control(tmp_path, monkeypatch):
    engine, m_id, acc_id, now_ts = _setup(tmp_path)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    # Complete sequential collections totaling the ₹70,000 rolling cap.
    base_ts = now_ts - 1000
    for i in range(14):
        _complete_collection(
            engine, m_id, acc_id, 500000, base_ts + i,
            "evt%02d" % i + "0" * 58, "rrn%02d" % i + "0" * 56,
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


def test_daace_signal_starts_observation(tmp_path, monkeypatch):
    engine, m_id, acc_id, now_ts = _setup(tmp_path)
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


def test_daace_deterministic_match_and_certify(tmp_path, monkeypatch):
    engine, m_id, acc_id, now_ts = _setup(tmp_path)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    copy_time = now_ts
    credit_time = copy_time + 30

    with engine.begin() as conn:
        d = agentic_daace.create_daace(
            conn, merchant_id=m_id, account_id=acc_id, amount_paise=50000,
        )
        agentic_daace.record_signal(
            conn, daace_id=d["id"], event="copy_successful",
        )
        agentic_daace.start_observation(conn, d["id"])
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

    # Certification yields a signed certificate and closes the DAACE.
    with engine.begin() as conn:
        cert = agentic_daace.certify_daace(
            conn, daace_id=d["id"], signature="sig-123", key_id="kms-key-1",
        )
    assert cert["certificate_id"].startswith("cert_")
    assert cert["rrn"] == "123456789012"
    assert cert["collection_duration_seconds"] == credit_time - copy_time

    with engine.connect() as conn:
        inst = agentic_daace.get_daace(conn, d["id"])
        assert inst["state"] == "CERTIFIED"
        assert inst["terminal"] is True
        assert inst["closed_at"] is not None


def test_daace_vpa_reuse_after_close(tmp_path, monkeypatch):
    engine, m_id, acc_id, now_ts = _setup(tmp_path)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    _complete_collection(
        engine, m_id, acc_id, 50000, now_ts,
        "e1" + "0" * 63, "111111111111" + "0" * 66,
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


def test_daace_rrn_consumed_once(tmp_path, monkeypatch):
    engine, m_id, acc_id, now_ts = _setup(tmp_path)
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
            conn, event_id="eA" + "0" * 62, account_id=acc_id, amount_paise=50000,
            currency="INR", rrn="222222222222" + "0" * 66,
            bank_credit_timestamp=now_ts + 10,
            observer_ingestion_timestamp=now_ts + 12,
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


def test_daace_timeout_reaper(tmp_path, monkeypatch):
    engine, m_id, acc_id, now_ts = _setup(tmp_path)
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


def test_daace_api_collection_endpoint(tmp_path, monkeypatch):
    engine, m_id, acc_id, now_ts = _setup(tmp_path)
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
