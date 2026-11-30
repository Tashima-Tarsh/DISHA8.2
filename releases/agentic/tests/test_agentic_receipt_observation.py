import hashlib

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select

from checkout import agentic_app, agentic_vision_api
from checkout.agentic_api import now
from checkout.agentic_storage import accounts, amount_reservations, merchants, metadata, orders, receipt_observations


@pytest.fixture
def api(monkeypatch, tmp_path):
    # Each request and background observer needs its own SQLite connection;
    # a shared StaticPool connection can roll back another thread’s transaction.
    engine = create_engine(f"sqlite:///{tmp_path / 'receipt-observations.db'}", connect_args={"check_same_thread": False})
    metadata.create_all(engine)
    merchant, account, order = "a" * 32, "b" * 32, "c" * 48
    with engine.begin() as conn:
        conn.execute(merchants.insert().values(id=merchant, name="fixture", token_hash="x" * 64))
        conn.execute(accounts.insert().values(id=account, merchant_id=merchant, vpa="fixture@example",
            bank="fixture", holder="fixture", account_cipher="fixture", mobile_cipher="fixture", last4="0000", account_type="PERSONAL"))
        conn.execute(orders.insert().values(id=order, merchant_id=merchant, account_id=account,
            amount_minor=100, created=now(), expires=now()+1800, status="AWAITING_PAYMENT"))
        conn.execute(amount_reservations.insert().values(order_id=order, account_id=account, payable_minor=100))
    monkeypatch.setattr(agentic_app, "make_engine", lambda: engine)
    monkeypatch.setattr(agentic_app, "initialize", lambda _: None)
    monkeypatch.setenv("AGENTIC_OWNER_TOKEN", "a" * 43)
    monkeypatch.setenv("AGENTIC_ACCOUNT_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("AGENTIC_VISION_LAB", "1")
    monkeypatch.setenv("AGENTIC_RECEIPT_INGEST", "1")
    monkeypatch.setenv("AGENTIC_RECEIPT_TOKEN", "b" * 43)
    agentic_vision_api._frame_times.clear()
    with TestClient(agentic_app.app) as client:
        yield client, engine, order
    engine.dispose()


def headers(**extra):
    return {"Authorization": "Bearer " + "b" * 43, "Content-Type": "image/png", **extra}


def test_authenticated_frames_are_scoped_replay_safe_and_non_financial(api, monkeypatch):
    client, engine, order = api
    monkeypatch.setattr(agentic_vision_api, "analyze_image", lambda *_: {
        "decision":"VISUAL_SUCCESS", "financially_verified":False, "checkout_changed":False,
        "reference_digest": "d"*64,
    })
    assert client.post(f"/api/checkout/{order}/receipt-observation", content=b"frame").status_code == 401
    assert client.post(f"/api/checkout/{order}/receipt-observation", headers=headers(**{"X-Agentic-Synthetic":"1"}), content=b"frame").status_code == 403
    dry = client.post(f"/api/checkout/{order}/receipt-observation?dry_run=1", headers=headers(**{"X-Agentic-Synthetic":"1"}), content=b"frame")
    assert dry.json()["recognized"] is True and dry.json()["dry_run"] is True
    assert client.get(f"/api/checkout/{order}").json().get("receipt_observation") is None
    result = client.post(f"/api/checkout/{order}/receipt-observation", headers=headers(), content=b"frame")
    assert result.json()["recognized"] is True
    observation = client.get(f"/api/checkout/{order}").json()["receipt_observation"]
    assert observation == {"order_id":order, "decision":"VISUAL_SUCCESS", "advance_research":True, "financially_verified":False, "checkout_changed":False}
    replay = client.post(f"/api/checkout/{order}/receipt-observation", headers=headers(), content=b"frame")
    assert replay.json()["replayed"] is True
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(receipt_observations)) == 1
        assert conn.scalar(select(orders.c.status)) == "AWAITING_PAYMENT"
        assert conn.scalar(select(receipt_observations.c.frame_digest)) == hashlib.sha256(b"frame").hexdigest()


def test_failed_or_mismatched_frames_never_publish_observations(api, monkeypatch):
    client, _, order = api
    monkeypatch.setattr(agentic_vision_api, "analyze_image", lambda *_: {
        "decision":"AMOUNT_UNCONFIRMED", "financially_verified":False, "checkout_changed":False,
    })
    result = client.post(f"/api/checkout/{order}/receipt-observation", headers=headers(), content=b"different")
    assert result.json() == {"recognized":False, "decision":"AMOUNT_UNCONFIRMED", "financially_verified":False, "checkout_changed":False}
    assert "receipt_observation" not in client.get(f"/api/checkout/{order}").json()


def test_same_reference_different_image_other_order_is_rejected(api, monkeypatch):
    client, engine, order = api
    second = "e"*48
    with engine.begin() as conn:
        conn.execute(orders.insert().values(id=second,merchant_id="a"*32,account_id="b"*32,
            amount_minor=100,created=now(),expires=now()+1800,status="AWAITING_PAYMENT"))
    monkeypatch.setattr(agentic_vision_api, "analyze_image", lambda *_: {
        "decision":"VISUAL_SUCCESS","reference_digest":"f"*64})
    first = client.post(f"/api/checkout/{order}/receipt-observation",headers=headers(),content=b"first")
    assert first.status_code == 200
    assert client.post(f"/api/checkout/{second}/receipt-observation",headers=headers(),content=b"edited").status_code == 409
    assert "receipt_observation" not in client.get(f"/api/checkout/{second}").json()
    monkeypatch.setenv("AGENTIC_RECEIPT_INGEST","0")
    assert client.post(f"/api/checkout/{second}/receipt-observation",headers=headers(),content=b"edited").status_code == 404
