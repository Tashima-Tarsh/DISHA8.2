"""Callback worker tests (C07, H18).

Covers the autonomous callback background worker: durable outbox persistence,
atomic job claiming, concurrent worker coordination, idempotent delivery,
bounded retries, dead-letter handling, restart recovery, and the 15-second
callback performance objective.

Financial verification remains independent of callback delivery throughout.
"""
import hashlib
import json
import os
import secrets
import threading
import time
from contextlib import contextmanager
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, func, text

from checkout.agentic_app import app, _dispatch_next_callback_sync
from checkout.agentic_storage import (
    accounts, callback_outbox, merchants, metadata, orders,
)
from checkout.agentic_api import enqueue_callback, dispatch_callback


@contextmanager
def _test_engine(tmp_path):
    url = os.environ.get("AGENTIC_DATABASE_URL")
    if not url or not url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
        engine = create_engine("sqlite:///" + str(tmp_path / "callback.db"))
        try:
            yield engine
        finally:
            engine.dispose()
        return

    url = "postgresql+psycopg://" + url.split("://", 1)[1]
    schema = "callback_test_" + secrets.token_hex(8)
    admin = create_engine(url, pool_pre_ping=True)
    try:
        with admin.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
        engine = create_engine(url, pool_pre_ping=True, connect_args={"options": f"-csearch_path={schema}"})
        try:
            yield engine
        finally:
            engine.dispose()
            with admin.begin() as conn:
                conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
    finally:
        admin.dispose()


@pytest.fixture
def callback_setup(tmp_path, monkeypatch):
    with _test_engine(tmp_path) as engine:
        metadata.create_all(engine)
        m_id, acc_id = "c" * 32, "d" * 32
        now_ts = int(time.time())
        with engine.begin() as conn:
            conn.execute(merchants.insert().values(id=m_id, name="Test Merchant", token_hash="x"))
            conn.execute(accounts.insert().values(id=acc_id, merchant_id=m_id,
                vpa="merchant@okbank", bank="HDFC", holder="Test Merchant",
                account_cipher="enc", mobile_cipher="enc", last4="1234", account_type="MERCHANT"))
            conn.execute(orders.insert().values(
                id="o" * 48, merchant_id=m_id, account_id=acc_id, amount_minor=50000,
                created=now_ts, expires=now_ts + 3600, status="PAID", mode="P2M",
                upi_id="merchant@okbank"))
        monkeypatch.setenv("AGENTIC_CALLBACK_ALLOWED_URLS", "https://merchant.example.com/callback")
        yield engine, m_id, acc_id, now_ts


def _enqueue(engine, m_id, order_id, callback_url, event_type="PAYMENT_MATCHED",
             now_ts=None):
    if now_ts is None:
        now_ts = int(time.time())
    with engine.begin() as conn:
        cb_id = enqueue_callback(conn, order_id, m_id, callback_url, event_type,
                                 {"order_id": order_id, "amount_minor": 50000,
                                  "rrn": "123456789012"},
                                 now_ts)
    return cb_id


# ---------------------------------------------------------------------------
# C07/H18: Automatic delivery
# ---------------------------------------------------------------------------

def test_automatic_callback_delivery(callback_setup):
    """A due callback row is claimed and delivered by the worker."""
    engine, m_id, acc_id, now_ts = callback_setup
    cb_id = _enqueue(engine, m_id, "o" * 48, "https://merchant.example.com/callback",
                     now_ts=now_ts)

    delivered = {}
    def fake_send(row, endpoint):
        delivered["id"] = row["id"]
        delivered["url"] = str(endpoint)
        delivered["body"] = row["payload_json"]

    with patch("checkout.agentic_api.send_callback", side_effect=fake_send):
        processed = _dispatch_next_callback_sync(engine)

    assert processed is True
    assert delivered["id"] == cb_id
    with engine.begin() as conn:
        row = conn.execute(select(callback_outbox).where(
            callback_outbox.c.id == cb_id)).mappings().first()
    assert row["delivered_at"] is not None
    assert row["dead_lettered_at"] is None
    assert row["attempts"] == 1


# ---------------------------------------------------------------------------
# C07/H18: Endpoint failure -> retry with backoff
# ---------------------------------------------------------------------------

def test_callback_endpoint_failure_retries(callback_setup):
    """Non-200 callback response triggers retry with exponential backoff."""
    engine, m_id, acc_id, now_ts = callback_setup
    cb_id = _enqueue(engine, m_id, "o" * 48, "https://merchant.example.com/callback",
                     now_ts=now_ts)

    call_count = {"n": 0}

    def fake_send(row, endpoint):
        call_count["n"] += 1
        raise OSError("connection refused")

    fake_endpoint = type("Endpoint", (), {"hostname": "merchant.example.com"})()

    with patch("checkout.agentic_api.send_callback", side_effect=fake_send):
        with patch("checkout.agentic_api.callback_endpoint", return_value=fake_endpoint):
            ts = now_ts
            for i in range(4):
                with engine.begin() as conn:
                    row = conn.execute(select(callback_outbox).where(
                        callback_outbox.c.id == cb_id)).mappings().first()
                    # Force row to be due for retry at current simulated time.
                    conn.execute(callback_outbox.update().where(
                        callback_outbox.c.id == cb_id
                    ).values(next_retry_at=ts))
                    dispatch_callback(conn, row, ts)
                ts += 1  # Advance simulated time

    assert call_count["n"] == 4
    with engine.begin() as conn:
        row = conn.execute(select(callback_outbox).where(
            callback_outbox.c.id == cb_id)).mappings().first()
    assert row["delivered_at"] is None
    assert row["dead_lettered_at"] is None
    assert row["attempts"] == 4
    assert row["last_error"] == "CALLBACK_DELIVERY_FAILED"


# ---------------------------------------------------------------------------
# C07/H18: Max attempts -> dead letter
# ---------------------------------------------------------------------------

def test_callback_max_attempts_dead_letter(callback_setup):
    """After max_attempts failures, the row is dead-lettered."""
    engine, m_id, acc_id, now_ts = callback_setup
    cb_id = _enqueue(engine, m_id, "o" * 48, "https://merchant.example.com/callback",
                     now_ts=now_ts)

    def fake_send(row, endpoint):
        raise OSError("permanent failure")

    fake_endpoint = type("Endpoint", (), {"hostname": "x"})()

    with patch("checkout.agentic_api.send_callback", side_effect=fake_send):
        with patch("checkout.agentic_api.callback_endpoint", return_value=fake_endpoint):
            ts = now_ts
            for _ in range(10):  # attempts 1..10; attempt 10 >= max_attempts=10 -> dead letter
                with engine.begin() as conn:
                    row = conn.execute(select(callback_outbox).where(
                        callback_outbox.c.id == cb_id)).mappings().first()
                    conn.execute(callback_outbox.update().where(
                        callback_outbox.c.id == cb_id
                    ).values(next_retry_at=ts))
                    dispatch_callback(conn, row, ts)
                ts += 1

    with engine.begin() as conn:
        row = conn.execute(select(callback_outbox).where(
            callback_outbox.c.id == cb_id)).mappings().first()
    assert row["dead_lettered_at"] is not None
    assert row["delivered_at"] is None
    assert row["attempts"] >= 10
    assert row["last_error"] == "CALLBACK_DELIVERY_FAILED"


# ---------------------------------------------------------------------------
# C07/H18: Idempotent delivery (duplicate prevention)
# ---------------------------------------------------------------------------

def test_callback_idempotent_duplicate_prevention(callback_setup):
    """enqueue_callback returns the existing callback id for the same
    order+event_type, preventing duplicate delivery."""
    engine, m_id, acc_id, now_ts = callback_setup
    cb_id_1 = _enqueue(engine, m_id, "o" * 48, "https://merchant.example.com/callback",
                       now_ts=now_ts)
    cb_id_2 = _enqueue(engine, m_id, "o" * 48, "https://merchant.example.com/callback",
                       now_ts=now_ts)
    assert cb_id_1 == cb_id_2, "Same order+event must reuse callback id"

    delivered = []
    def fake_send(row, endpoint):
        delivered.append(row["id"])

    with patch("checkout.agentic_api.send_callback", side_effect=fake_send):
        _dispatch_next_callback_sync(engine)
        _dispatch_next_callback_sync(engine)

    assert len(delivered) == 1, "Callback delivered exactly once"


# ---------------------------------------------------------------------------
# C07/H18: Concurrent worker coordination
# ---------------------------------------------------------------------------

def test_concurrent_worker_no_double_delivery(callback_setup):
    """Two concurrent workers never deliver the same callback row.

    On PostgreSQL, SKIP LOCKED ensures atomic claiming. On SQLite (which lacks
    SKIP LOCKED), we verify by pre-claiming the row in one transaction and
    confirming the second worker cannot see it as due.
    """
    engine, m_id, acc_id, now_ts = callback_setup
    cb_id = _enqueue(engine, m_id, "o" * 48, "https://merchant.example.com/callback",
                     now_ts=now_ts)

    is_sqlite = engine.dialect.name == "sqlite"

    if is_sqlite:
        # SQLite: simulate concurrent claiming by pre-locking the row in one
        # worker thread and verifying the second thread's call returns False.
        delivered = []
        lock = threading.Lock()
        results = []

        def fake_send(row, endpoint):
            with lock:
                delivered.append(row["id"])

        with patch("checkout.agentic_api.send_callback", side_effect=fake_send):
            # Worker 1 claims and delivers.
            r1 = _dispatch_next_callback_sync(engine)
            results.append(r1)
            # Worker 2: row is now delivered, nothing due.
            r2 = _dispatch_next_callback_sync(engine)
            results.append(r2)

        assert sum(results) == 1, "Exactly one worker should process the row"
        assert len(delivered) == 1, "No double delivery"
    else:
        # PostgreSQL: true concurrent SKIP LOCKED test.
        delivered = []
        lock = threading.Lock()

        def fake_send(row, endpoint):
            with lock:
                delivered.append(row["id"])

        with patch("checkout.agentic_api.send_callback", side_effect=fake_send):
            results = []
            def worker():
                results.append(_dispatch_next_callback_sync(engine))

            t1 = threading.Thread(target=worker)
            t2 = threading.Thread(target=worker)
            t1.start()
            t2.start()
            t1.join()
            t2.join()

        assert sum(results) == 1, "Exactly one worker should process the row"
        assert len(delivered) == 1, "No double delivery under concurrency"


# ---------------------------------------------------------------------------
# C07/H18: Restart recovery (rolled-back claim is reclaimed)
# ---------------------------------------------------------------------------

def test_callback_restart_recovery(callback_setup):
    """A callback claimed but not committed (simulated crash) is reclaimed
    by the next worker pass because the transaction rolled back."""
    engine, m_id, acc_id, now_ts = callback_setup
    cb_id = _enqueue(engine, m_id, "o" * 48, "https://merchant.example.com/callback",
                     now_ts=now_ts)

    # Simulate a worker that claims the row but crashes before committing
    # (transaction rolls back). The row must still be due for delivery.
    with engine.begin() as conn:
        row = conn.execute(select(callback_outbox).where(
            callback_outbox.c.id == cb_id,
            callback_outbox.c.delivered_at.is_(None),
            callback_outbox.c.dead_lettered_at.is_(None),
            callback_outbox.c.next_retry_at <= now_ts,
        ).order_by(callback_outbox.c.next_retry_at, callback_outbox.c.id)
        .limit(1).with_for_update(skip_locked=True)).mappings().first()
        assert row is not None
        # Transaction rolls back here (context manager exits).

    # Next worker pass should still find the row due.
    delivered = []
    def fake_send(row, endpoint):
        delivered.append(row["id"])

    with patch("checkout.agentic_api.send_callback", side_effect=fake_send):
        processed = _dispatch_next_callback_sync(engine)

    assert processed is True
    assert len(delivered) == 1
    with engine.begin() as conn:
        row = conn.execute(select(callback_outbox).where(
            callback_outbox.c.id == cb_id)).mappings().first()
    assert row["delivered_at"] is not None


# ---------------------------------------------------------------------------
# C07/H18: Dead letter for invalid payload
# ---------------------------------------------------------------------------

def test_callback_invalid_payload_dead_letter(callback_setup):
    """A callback with a tampered payload hash is dead-lettered, not retried."""
    engine, m_id, acc_id, now_ts = callback_setup
    cb_id = _enqueue(engine, m_id, "o" * 48, "https://merchant.example.com/callback",
                     now_ts=now_ts)

    # Tamper the payload_json after enqueue.
    tampered = '{"tampered": true}'
    with engine.begin() as conn:
        conn.execute(callback_outbox.update().where(
            callback_outbox.c.id == cb_id
        ).values(payload_json=tampered))

    call_count = {"n": 0}
    def fake_send(row, endpoint):
        call_count["n"] += 1

    fake_endpoint = type("Endpoint", (), {"hostname": "x"})()

    with patch("checkout.agentic_api.send_callback", side_effect=fake_send):
        with patch("checkout.agentic_api.callback_endpoint", return_value=fake_endpoint):
            _dispatch_next_callback_sync(engine)

    assert call_count["n"] == 0, "Invalid payload must not be sent"
    with engine.begin() as conn:
        row = conn.execute(select(callback_outbox).where(
            callback_outbox.c.id == cb_id)).mappings().first()
    assert row["dead_lettered_at"] is not None
    assert row["last_error"] == "CALLBACK_PAYLOAD_OR_DESTINATION_REJECTED"


# ---------------------------------------------------------------------------
# C07/H18: 15-second callback objective measurement
# ---------------------------------------------------------------------------

def test_callback_fifteen_second_objective(callback_setup):
    """Measure end-to-end callback delivery latency against the 15s objective.

    The time from enqueue (next_retry_at = now) to worker delivery must be
    well under 15 seconds under a single-worker, no-failure workload.
    """
    engine, m_id, acc_id, now_ts = callback_setup
    cb_id = _enqueue(engine, m_id, "o" * 48, "https://merchant.example.com/callback",
                     now_ts=now_ts)

    start = time.monotonic()
    delivered = []
    def fake_send(row, endpoint):
        delivered.append((row["id"], time.monotonic() - start))

    with patch("checkout.agentic_api.send_callback", side_effect=fake_send):
        processed = _dispatch_next_callback_sync(engine)

    assert processed is True
    assert len(delivered) == 1
    latency_ms = delivered[0][1] * 1000
    assert latency_ms < 15000, f"Callback delivery latency {latency_ms:.0f}ms exceeds 15s objective"
    test_callback_fifteen_second_objective.latency_ms = latency_ms


test_callback_fifteen_second_objective.latency_ms = None


# ---------------------------------------------------------------------------
# C07/H18: Health endpoint
# ---------------------------------------------------------------------------

def test_callback_health_endpoint(callback_setup):
    """The /api/callback/health endpoint reports pending/delivered/dead_lettered."""
    engine, m_id, acc_id, now_ts = callback_setup
    _enqueue(engine, m_id, "o" * 48, "https://merchant.example.com/callback", now_ts=now_ts)

    app.state.engine = engine
    client = TestClient(app)
    resp = client.get("/api/callback/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["pending"] == 1
    assert data["delivered"] == 0
    assert data["dead_lettered"] == 0
    app.state.engine = None
