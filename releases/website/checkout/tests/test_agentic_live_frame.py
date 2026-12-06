"""Regression tests for the fail-closed continuous-frame endpoint."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from checkout import agentic_vision_api


@pytest.mark.parametrize("content_type", ["image/jpeg", "image/png", "image/webp", "text/plain"])
@pytest.mark.parametrize("flag", ["0", "1"])
def test_live_frame_rejects_unverified_evidence(monkeypatch, content_type, flag):
    monkeypatch.setenv("AGENTIC_AUTO_OBSERVE", flag)

    def unexpected_ocr(*args, **kwargs):
        pytest.fail("Unverified continuous frames must not reach OCR")

    monkeypatch.setattr(agentic_vision_api, "analyze_image", unexpected_ocr)
    app = FastAPI()
    app.include_router(agentic_vision_api.router)
    # Deliberately omit database configuration: the disabled route must not
    # access orders, write settlement, or consume payment evidence.
    with TestClient(app) as client:
        response = client.post(
            "/api/checkout/test-order/live/frame",
            content=b"synthetic test bytes",
            headers={"Content-Type": content_type},
        )
    assert response.status_code == 403
    assert response.json() == {"detail": "Automatic payment observation unavailable"}
