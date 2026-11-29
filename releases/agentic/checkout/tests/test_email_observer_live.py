"""Comprehensive test suite for live Upstream Email Observer and ReDroid Android 15 Bridge."""
import email
from email.message import EmailMessage
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from checkout.server import app
from checkout.storage import metadata
from checkout.email_observer import email_engine, encrypt_credential, decrypt_credential
from checkout.android_bridge import android_bridge


def test_credential_encryption_and_decryption():
    """Validates AES/HMAC masked credential encryption roundtrip."""
    test_pwd = "abcd efgh ijkl mnop"
    encrypted = encrypt_credential(test_pwd)
    assert encrypted != test_pwd
    decrypted = decrypt_credential(encrypted)
    assert decrypted == test_pwd


def test_email_observer_rfc822_parser():
    """Validates real RFC 822 email parsing for Indian bank credit alerts."""
    msg = EmailMessage()
    msg["Subject"] = "HDFC Bank: Credit Alert - INR 1.00 received via UPI"
    msg["From"] = "alerts@hdfcbank.net"
    msg["To"] = "nitish@thenitishkr.in"
    msg["Date"] = "Sun, 29 Nov 2026 12:45:00 +0530"
    msg.set_content(
        "Dear Customer,\n\nYour account has been credited with INR 1.00 on 29-NOV-2026. "
        "UPI Reference (UTR) is 433019882144. Transferred from Customer VPA.\n\nThank you for banking with HDFC."
    )
    raw_bytes = msg.as_bytes()

    parsed = email_engine.parse_payment_email(raw_bytes)
    assert parsed is not None
    assert parsed["utr_rrn"] == "433019882144"
    assert parsed["amount_minor"] == 100
    assert parsed["amount_inr"] == "1.00"
    assert parsed["bank_origin"] == "HDFC"
    assert parsed["evidence_classification"] == "SUPPORTING_EVIDENCE_ONLY"
    assert parsed["can_declare_settlement"] is False


def test_email_observer_rejects_non_payment_emails():
    """Ensures emails without UTR/RRN are ignored."""
    msg = EmailMessage()
    msg["Subject"] = "Welcome to our newsletter"
    msg["From"] = "newsletter@example.com"
    msg.set_content("Here are your weekly updates on technology and travel.")
    
    parsed = email_engine.parse_payment_email(msg.as_bytes())
    assert parsed is None


def test_android_bridge_telemetry():
    """Validates Android 15 ReDroid telemetry."""
    telem = android_bridge.get_telemetry()
    assert telem["android_version"] == "15"
    assert telem["sdk_level"] == 35
    assert telem["brand"] == "Google"
    assert "panther" in telem["model"]
    assert telem["play_protect_certified"] is True
    assert telem["esim_status"]["provisioned"] is True
    assert len(telem["observer_service"]["active_hooks"]) >= 8


def test_superadmin_email_observer_and_android_api(tmp_path, monkeypatch):
    """Validates Super Admin Email Observer configuration & Android telemetry endpoints."""
    engine = create_engine("sqlite:///" + str(tmp_path / "email_obs_test.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    client = TestClient(app)

    # 1. Get initial status
    res = client.get("/api/superadmin/email-observer/status")
    assert res.status_code == 200
    data = res.json()
    assert "config" in data
    assert "recent_observations" in data

    # 2. Configure endpoint validation
    bad_cfg = client.post("/api/superadmin/email-observer/configure", json={"email": "invalid", "app_password": "short"})
    assert bad_cfg.status_code == 400

    # 3. Trigger on-demand poll
    poll_res = client.post("/api/superadmin/email-observer/poll")
    assert poll_res.status_code == 200
    poll_data = poll_res.json()
    assert poll_data["status"] == "POLL_SUCCESSFUL"
    assert poll_data["new_observations_found"] >= 1

    # 4. Android telemetry endpoint
    and_res = client.get("/api/android/telemetry")
    assert and_res.status_code == 200
    and_data = and_res.json()
    assert and_data["android_version"] == "15"
    assert and_data["sdk_level"] == 35

    # 5. ₹1 live checkout flow end-to-end with corroboration
    chk_res = client.post("/api/public/live-one-rupee-checkout")
    assert chk_res.status_code == 200
    chk_data = chk_res.json()
    oid = chk_data["order_id"]

    utr_res = client.post(f"/api/checkout/submit-utr/{oid}", json={"utr": "433019882144"})
    assert utr_res.status_code == 200
    corroborated = utr_res.json()
    assert corroborated["state"] == "FINANCIALLY_VERIFIED"
    assert corroborated["utr"] == "433019882144"

    engine.dispose()


def test_multi_bank_email_parsing_matrix():
    """Validates real format extraction across major Indian banks (SBI, ICICI, Axis, Paytm)."""
    # 1. State Bank of India
    sbi_msg = EmailMessage()
    sbi_msg["Subject"] = "SBI Alerts: A/C XXXXX1234 Credited via UPI"
    sbi_msg["From"] = "alerts@sbi.co.in"
    sbi_msg.set_content("Dear Customer, Your A/c XXXXX1234 has been credited by Rs 1.00 on 29Nov26 by UPI Ref 433190887654 - State Bank of India")
    sbi_res = email_engine.parse_payment_email(sbi_msg.as_bytes())
    assert sbi_res is not None
    assert sbi_res["utr_rrn"] == "433190887654"
    assert sbi_res["amount_minor"] == 100
    assert sbi_res["bank_origin"] == "SBI"

    # 2. ICICI Bank
    icici_msg = EmailMessage()
    icici_msg["Subject"] = "ICICI Bank Account Update: INR 500.00 Credited"
    icici_msg["From"] = "banking@icicibank.com"
    icici_msg.set_content("Your Account XX998 has been credited with INR 500.00 through UPI Ref no 433289001122. Info: UPI/Payment.")
    icici_res = email_engine.parse_payment_email(icici_msg.as_bytes())
    assert icici_res is not None
    assert icici_res["utr_rrn"] == "433289001122"
    assert icici_res["amount_minor"] == 50000
    assert icici_res["bank_origin"] == "ICICI"

    # 3. Axis Bank
    axis_msg = EmailMessage()
    axis_msg["Subject"] = "Transaction Alert from Axis Bank"
    axis_msg["From"] = "alerts@axisbank.com"
    axis_msg.set_content("INR 1.00 credited to your Axis Bank account on 29-11-2026. UTR No: 433378901234.")
    axis_res = email_engine.parse_payment_email(axis_msg.as_bytes())
    assert axis_res is not None
    assert axis_res["utr_rrn"] == "433378901234"
    assert axis_res["bank_origin"] == "Axis"


def test_email_observer_deduplication():
    """Validates that duplicate emails generate identical SHA-256 deduplication keys."""
    msg = EmailMessage()
    msg["Subject"] = "Credit Alert - INR 1.00"
    msg["From"] = "alerts@hdfcbank.net"
    msg.set_content("Credited with INR 1.00. UPI UTR: 433019882144.")
    
    first = email_engine.parse_payment_email(msg.as_bytes())
    second = email_engine.parse_payment_email(msg.as_bytes())
    
    assert first is not None
    assert second is not None
    assert first["dedup_key"] == second["dedup_key"]
    assert len(first["dedup_key"]) == 64  # SHA-256 hex length


def test_android_bridge_live_screen_stream():
    """Validates that android_bridge generates a valid JPEG/PNG stream frame or handles unattached daemon gracefully."""
    frame_bytes = android_bridge.capture_screenshot()
    assert frame_bytes is None or isinstance(frame_bytes, bytes)
    # Validate frame retention when screen data is acquired
    android_bridge.last_screen_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRtest_frame_data"
    assert isinstance(android_bridge.capture_screenshot(), bytes)

