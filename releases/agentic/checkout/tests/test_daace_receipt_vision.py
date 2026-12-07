"""Canonical DAACE receipt observations are informational and fail closed."""
from unittest.mock import MagicMock, Mock
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from checkout import agentic_vision_api as vision

ID = "daace_" + "a" * 40
PATH = f"/api/daace/{ID}/vision/receipt"
HEADERS = {"origin": "https://agenticpay.thenitishkr.in", "content-type": "image/png"}
INSTANCE = {"public_identity": "DISHA-ABCDEF123456", "amount_paise": 100,
            "receiving_vpa": "fixture@upi", "state": "OBSERVING", "terminal": False,
            "observation_window_ends_at": 200}
MATCH = {"sensitive_content": False, "success": True, "amount_minor": 100,
         "payee": "fixture@upi", "reference": "123456789012"}


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(vision.router)
    # An engine with no transaction/write API: only the read-only lookup is permitted.
    engine = MagicMock()
    engine.begin.side_effect = AssertionError("Financial write attempted")
    app.state.engine = engine
    monkeypatch.setattr(vision.agentic_daace, "get_daace", lambda conn, ident: dict(INSTANCE))
    monkeypatch.setattr(vision, "now", lambda: 100)
    monkeypatch.setattr(vision, "analyze_live_frame", lambda data: dict(MATCH))
    vision._daace_vision_attempts.clear()
    with TestClient(app) as c:
        yield c
    engine.begin.assert_not_called()
    vision._daace_vision_attempts.clear()


@pytest.mark.parametrize("change,expected", [
    ({}, "VISUAL_MATCH"),
    ({"sensitive_content": True}, "SENSITIVE_CONTENT_REJECTED"),
    ({"success": False}, "SUCCESS_UNCONFIRMED"),
    ({"amount_minor": 101}, "AMOUNT_UNCONFIRMED"),
    ({"payee": "other@upi"}, "RECIPIENT_UNCONFIRMED"),
    ({"reference": None}, "REFERENCE_UNCONFIRMED"),
])
def test_verdict_never_certifies(client, monkeypatch, change, expected):
    monkeypatch.setattr(vision, "analyze_live_frame", lambda data: dict(MATCH, **change))
    res = client.post(PATH, headers=HEADERS, content=b"fixture")
    assert res.status_code == 200
    assert res.json() == {"decision": expected, "financially_verified": False,
                          "checkout_changed": False, "media_retained": False}


def test_invalid_origin(client, monkeypatch):
    analyze = Mock()
    monkeypatch.setattr(vision, "analyze_live_frame", analyze)
    assert client.post(PATH, headers=dict(HEADERS, origin="https://example.invalid"), content=b"x").status_code == 403
    analyze.assert_not_called()


def test_deadline_and_terminal(client, monkeypatch):
    analyze = Mock()
    monkeypatch.setattr(vision, "analyze_live_frame", analyze)
    monkeypatch.setattr(vision, "now", lambda: 200)
    assert client.post(PATH, headers=HEADERS, content=b"x").status_code == 410
    monkeypatch.setattr(vision, "now", lambda: 100)
    monkeypatch.setattr(vision.agentic_daace, "get_daace", lambda conn, ident: dict(INSTANCE, terminal=True))
    assert client.post(PATH, headers=HEADERS, content=b"x").status_code == 410
    analyze.assert_not_called()


def test_expiry_during_ocr(client, monkeypatch):
    times = iter([100, 200])
    monkeypatch.setattr(vision, "now", lambda: next(times))
    assert client.post(PATH, headers=HEADERS, content=b"x").status_code == 410


def test_reject_malformed_id_and_body(client, monkeypatch):
    analyze = Mock()
    monkeypatch.setattr(vision, "analyze_live_frame", analyze)
    assert client.post("/api/daace/invalid/vision/receipt", headers=HEADERS, content=b"x").status_code == 404
    assert client.post(PATH, headers=dict(HEADERS, **{"content-type": "text/plain"}), content=b"x").status_code == 415
    monkeypatch.setattr(vision, "MAX_BYTES", 2)
    assert client.post(PATH, headers=HEADERS, content=b"xxx").status_code == 413
    analyze.assert_not_called()


def test_diagnostic_is_bounded_and_nonfinancial(client, caplog):
    path = f"/api/daace/{ID}/vision/diagnostic/VISION_UNSUPPORTED"
    vision._diagnostic_times.clear()
    vision._diagnostic_seen.clear()
    try:
        assert client.post(path, headers=HEADERS).status_code == 204
        assert client.post(path, headers=HEADERS).status_code == 204
        assert caplog.text.count("event=VISION_UNSUPPORTED") == 1
        assert "ref=DISHA-ABCDEF123456" in caplog.text
        assert "source=client" in caplog.text
        assert client.post(path, headers=dict(HEADERS, origin="https://example.invalid")).status_code == 403
        assert client.post(path.replace("VISION_UNSUPPORTED", "PAYMENT_VERIFIED"), headers=HEADERS).status_code == 404
    finally:
        vision._diagnostic_times.clear()
        vision._diagnostic_seen.clear()


def test_server_trace_has_no_private_receipt_fields(client, caplog):
    assert client.post(PATH, headers=HEADERS, content=b"fixture").status_code == 200
    assert "DAACE_VISION_FRAME_RECEIVED" in caplog.text
    assert "DAACE_VISION_OCR_COMPLETED" in caplog.text
    assert "decision=VISUAL_MATCH" in caplog.text
    assert MATCH["reference"] not in caplog.text
    assert MATCH["payee"] not in caplog.text
    assert client.post(PATH, headers=dict(HEADERS, origin="https://example.invalid"), content=b"x").status_code == 403
    assert "DAACE_VISION_REJECTED" in caplog.text
    assert "status=403" in caplog.text


def test_canonical_react_origin_with_production_allowlist(client, monkeypatch, caplog):
    monkeypatch.setenv("AGENTIC_LOGIN_ALLOWED_ORIGINS",
                       "https://superadmin.disha8-2.thenitishkr.in,"
                       "https://merchant.disha8-2.thenitishkr.in,"
                       "https://checkout.disha8-2.thenitishkr.in")
    headers = dict(HEADERS, origin="https://disha8-2.thenitishkr.in")
    diagnostic = f"/api/daace/{ID}/vision/diagnostic/VISION_TRIGGERED"
    vision._diagnostic_times.clear()
    vision._diagnostic_seen.clear()
    try:
        assert client.post(diagnostic, headers=headers).status_code == 204
        assert "event=VISION_TRIGGERED" in caplog.text
        result = client.post(PATH, headers=headers, content=b"fixture")
        assert result.status_code == 200
        assert result.json()["decision"] == "VISUAL_MATCH"
        assert result.json()["financially_verified"] is False
        for origin in ("https://disha8-2.thenitishkr.in.evil.invalid",
                       "http://disha8-2.thenitishkr.in", "null", ""):
            invalid = dict(HEADERS, origin=origin)
            assert client.post(diagnostic, headers=invalid).status_code == 403
            assert client.post(PATH, headers=invalid, content=b"x").status_code == 403
        # The existing shared login guard is deliberately not broadened.
        from types import SimpleNamespace
        with pytest.raises(HTTPException) as exc:
            vision.require_same_origin(SimpleNamespace(method="POST", headers=headers))
        assert exc.value.status_code == 403
    finally:
        vision._diagnostic_times.clear()
        vision._diagnostic_seen.clear()
