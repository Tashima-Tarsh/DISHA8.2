"""Universal Observer tests — synthetic fixtures only.

Covers provider discovery, bank email parsers, parser registry classification,
bank capability registry, observer engine credential encryption, OCR engine
status (unavailable -> unsupported), and DAACE observer ingestion with
mocked DAACE (no real provider connections, no live mailboxes).
"""
import base64
import hashlib
import json
import os
import secrets
import time
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text

from checkout import agentic_daace, observer_api, observer_workers
from checkout.agentic_app import app
from checkout.saas_intel_api import merchant_email_observer
from checkout.agentic_storage import (
    accounts,
    daace_bank_evidence,
    daace_instances,
    merchants,
    metadata,
    observer_connectors,
    connector_credentials,
    connector_poll_state,
    connector_evidence,
    ocr_sources,
)
from checkout.universal_email_observer import (
    ProviderCredentialManager,
    UniversalEmailObserver,
    discover_provider,
    PROVIDER_REGISTRY,
    email_observer_engine,
)
from checkout.bank_email_parsers import (
    BANK_PARSER_REGISTRY,
    BANK_CAPABILITY_REGISTRY,
    AuthResult,
    ParsedTransaction,
    HdfcParser, AxisParser, SliceParser, IciciParser, SbiParser,
    KotakParser, IndusIndParser, IdfcParser, EquitasParser, UnionBankParser, HsbcParser,
)
from checkout.ocr_observer import ocr_observer
from checkout.daace_observer_integration import ingest_email_observation, ingest_ocr_extraction, ingest_observer_evidence


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def obs_setup(tmp_path):
    url = os.environ.get("AGENTIC_DATABASE_URL")
    admin = None
    schema = None
    if url:
        if url.startswith(("postgres://", "postgresql://")):
            url = "postgresql+psycopg://" + url.split("://", 1)[1]
        admin = create_engine(url, pool_pre_ping=True)
        schema = "obs_test_" + secrets.token_hex(8)
        with admin.begin() as conn:
            conn.execute(text("CREATE SCHEMA " + schema))
        engine = create_engine(url, pool_pre_ping=True,
                               connect_args={"options": "-csearch_path=" + schema})
    else:
        engine = create_engine("sqlite:///" + str(tmp_path / "obs.db"))
    try:
        metadata.create_all(engine)
        m_id, acc_id = "m" + secrets.token_hex(15), "a" + secrets.token_hex(15)
        now_ts = int(time.time())
        with engine.begin() as conn:
            conn.execute(merchants.insert().values(
                id=m_id, name="Test Merchant", token_hash="x",
                callback_url="https://merchant.example.test/callback"))
            conn.execute(accounts.insert().values(
                id=acc_id, merchant_id=m_id, vpa="merchant@okbank",
                bank="HDFC Bank", holder="Test Merchant",
                account_cipher="enc", mobile_cipher="enc", last4="1234",
                account_type="MERCHANT"))
        yield engine, m_id, acc_id, now_ts
    finally:
        engine.dispose()
        if admin:
            with admin.begin() as conn:
                conn.execute(text("DROP SCHEMA " + schema + " CASCADE"))
            admin.dispose()


# ---------------------------------------------------------------------------
# Provider discovery
# ---------------------------------------------------------------------------

def test_discover_gmail():
    r = discover_provider("user@gmail.com")
    assert r["provider"] == "gmail"
    assert r["imap_host"] == "imap.gmail.com"
    assert r["oauth_required"] is True
    assert r["idle_supported"] is False


def test_workspace_reuses_gmail_credentials_without_a_workspace_override(monkeypatch):
    monkeypatch.setenv("EMAIL_OBSERVER_GMAIL_CLIENT_ID", "test-client")
    monkeypatch.setenv("EMAIL_OBSERVER_GMAIL_CLIENT_SECRET", "test-secret")
    for suffix in ("CLIENT_ID", "CLIENT_SECRET", "SECRET_ARN"):
        monkeypatch.delenv(f"EMAIL_OBSERVER_GOOGLE_WORKSPACE_{suffix}", raising=False)
    assert ProviderCredentialManager().get_credentials("google_workspace") == {
        "client_id": "test-client", "client_secret": "test-secret",
    }


def test_google_callback_uses_persisted_mailbox_and_consumes_state(obs_setup, monkeypatch):
    engine, merchant_id, account_id, now_ts = obs_setup
    cipher = Fernet(Fernet.generate_key())
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "account_cipher", cipher, raising=False)
    with engine.begin() as conn:
        conn.execute(observer_connectors.insert().values(
            id="google-mail", merchant_id=merchant_id, account_id=account_id,
            mode="EMAIL", state="AUTHORIZATION_REQUIRED", provider="gmail",
            email_address="merchant@example.test", created_at=now_ts, updated_at=now_ts,
            oauth_state_hash=hashlib.sha256(b"test-state").hexdigest(),
            oauth_state_expires_at=now_ts + 600,
            oauth_verifier_cipher=cipher.encrypt(b"test-verifier").decode(),
        ))
    completion = MagicMock(return_value={"ok": True, "access_token": "test-access", "refresh_token": "test-refresh"})
    monkeypatch.setattr(observer_api._email_observer, "complete_authorization", completion)
    client = TestClient(app)
    url = "/api/v1/connectors/email/callback?code=test-code&state=test-state"
    result = client.get(url)
    assert result.status_code == 200, result.text
    assert result.json()["state"] == "CONNECTED"
    assert completion.call_args.kwargs["expected_email"] == "merchant@example.test"
    assert completion.call_args.kwargs["provider"] == "gmail"
    assert client.get(url + "&email=other@example.test&provider=outlook").status_code == 401
    completion.assert_called_once()

    monkeypatch.setattr(observer_workers, "_fetch_google_messages", lambda *_: [])
    monkeypatch.setattr(observer_workers, "_imap_connect_oauth", lambda *_: pytest.fail("Gmail must use the API"))
    assert observer_workers.poll_email_connectors(app) == 0
    with engine.connect() as conn:
        assert conn.scalar(select(observer_connectors.c.state)) == "MONITORING"
        assert conn.scalar(select(connector_poll_state.c.last_seen_timestamp)) >= now_ts
    status = merchant_email_observer(SimpleNamespace(app=app), merchant_id)
    assert status["status"] == "CONNECTED_MONITORING"
    assert status["receiving_vpa"] == "merchant@okbank"
    assert status["last_sync_timestamp"] >= now_ts
    assert merchant_email_observer(SimpleNamespace(app=app), "another-merchant")["status"] == "NOT_CONFIGURED"


def test_gmail_fetch_uses_original_bytes_and_follows_pages(monkeypatch):
    original = b"From: alerts@slice.bank.in\r\nSubject: UPI alert\r\n\r\nOriginal bytes"
    requested_pages = []

    def google(url, *, access, **kwargs):
        assert access == "test-access"
        parsed = urlsplit(url)
        assert parsed.netloc == "gmail.googleapis.com"
        query = parse_qs(parsed.query)
        if parsed.path.endswith("/messages"):
            assert query["labelIds"] == ["INBOX"]
            requested_pages.append(query.get("pageToken"))
            if query.get("pageToken") is None:
                return {"messages": [{"id": "one"}], "nextPageToken": "next"}
            return {"messages": [{"id": "one"}]}
        assert query["format"] == ["raw"]
        return {"raw": base64.urlsafe_b64encode(original).decode().rstrip("="), "internalDate": "999000"}

    monkeypatch.setattr(observer_workers, "_google", google)
    assert observer_workers._fetch_google_messages("test-access", 990, 1000) == [(999, original)]
    assert requested_pages == [None, ["next"]]


def test_discover_outlook():
    r = discover_provider("user@outlook.com")
    assert r["provider"] == "outlook"
    assert r["imap_host"] == "outlook.office365.com"


def test_discover_custom_domain():
    r = discover_provider("user@unknown.example.in")
    assert r["provider"] == "custom_imap"
    assert r["discovery_method"] == "custom_domain"


def test_discover_invalid():
    r = discover_provider("not-an-email")
    assert r["provider"] is None
    assert "error" in r


# ---------------------------------------------------------------------------
# Credential encryption
# ---------------------------------------------------------------------------

def test_credential_fernet_roundtrip():
    """Fernet (app.state.account_cipher) is the credential encryption mechanism."""
    from cryptography.fernet import Fernet
    key = Fernet.generate_key()
    cipher = Fernet(key)
    secret = "test_app_password_12345"
    enc = cipher.encrypt(secret.encode()).decode()
    assert enc != secret
    assert cipher.decrypt(enc.encode()).decode() == secret


# ---------------------------------------------------------------------------
# Bank email parsers — each supported bank
# ---------------------------------------------------------------------------

HDFC_MSG = """From: alerts@hdfcbank.com
To: merchant@okbank
Subject: UPI Credit Received
Date: Mon, 01 Dec 2026 10:00:00 +0530

Amount: Rs.500.00 credited to your account. UTR: 123456789012.
"""


def test_hdfc_parser_credit():
    p = HdfcParser()
    auth = AuthResult(dkim=True, spf=True, dmarc=True, trusted_receiver=True, passed=True)
    result = p.parse(HDFC_MSG, auth)
    assert result is not None
    assert result.bank_code == "HDFC"
    assert result.credit_debit == "CREDIT"
    assert result.amount_paise == 50000
    assert result.rrn == "123456789012"
    assert result.is_real_time_notification is True
    assert result.rejection_reason is None


def test_hdfc_parser_no_utr_rejected():
    p = HdfcParser()
    auth = AuthResult(passed=True)
    msg = "From: alerts@hdfcbank.com\nSubject: Credit\n\nAmount credited but no reference."
    result = p.parse(msg, auth)
    assert result is not None
    assert result.rejection_reason == "missing_amount_or_reference"


def test_hdfc_parser_auth_failed():
    p = HdfcParser()
    auth = AuthResult(passed=False, reason="dkim_fail")
    result = p.parse(HDFC_MSG, auth)
    assert result is not None
    assert result.rejection_reason == "auth_check_failed"


def test_axis_parser():
    p = AxisParser()
    auth = AuthResult(passed=True)
    msg = "From: alerts@axisbank.com\nTo: merchant@okbank\nSubject: UPI Credit\nAmount Rs.750.50 credited. UTR: 223344556677."
    result = p.parse(msg, auth)
    assert result.bank_code == "AXIS"
    assert result.amount_paise == 75050
    assert result.rrn == "223344556677"


def test_slice_parser():
    p = SliceParser()
    auth = AuthResult(passed=True)
    msg = "From: alerts@slice.bank.in\nTo: merchant@okbank\nSubject: UPI Credit\nAmount Rs.1000.00 credited. UTR: 334455667788."
    result = p.parse(msg, auth)
    assert result.bank_code == "SLICE"
    assert result.amount_paise == 100000


def test_icici_parser():
    p = IciciParser()
    auth = AuthResult(passed=True)
    msg = "From: alerts@icicibank.com\nAmount Rs.200.00 credited. UTR: 445566778899."
    result = p.parse(msg, auth)
    assert result.bank_code == "ICICI"
    assert result.amount_paise == 20000


def test_sbi_parser():
    p = SbiParser()
    auth = AuthResult(passed=True)
    msg = "From: alerts@sbi.co.in\nAmount Rs.3000.00 credited. UTR: 556677889900."
    result = p.parse(msg, auth)
    assert result.bank_code == "SBI"


def test_kotak_parser():
    p = KotakParser()
    auth = AuthResult(passed=True)
    msg = "From: alerts@kotak.com\nAmount Rs.400.00 credited. UTR: 667788990011."
    result = p.parse(msg, auth)
    assert result.bank_code == "KOTAK"


def test_indusind_parser():
    p = IndusIndParser()
    auth = AuthResult(passed=True)
    msg = "From: alerts@indusind.com\nAmount Rs.500.00 credited. UTR: 778899001122."
    result = p.parse(msg, auth)
    assert result.bank_code == "INDUSIND"


def test_idfc_parser():
    p = IdfcParser()
    auth = AuthResult(passed=True)
    msg = "From: alerts@idfcfirstbank.com\nAmount Rs.600.00 credited. UTR: 889900112233."
    result = p.parse(msg, auth)
    assert result.bank_code == "IDFC"


def test_equitas_parser():
    p = EquitasParser()
    auth = AuthResult(passed=True)
    msg = "From: alerts@equitasbank.com\nAmount Rs.700.00 credited. UTR: 990011223344."
    result = p.parse(msg, auth)
    assert result.bank_code == "EQUITAS"


def test_union_bank_parser():
    p = UnionBankParser()
    auth = AuthResult(passed=True)
    msg = "From: alerts@unionbankofindia.co.in\nAmount Rs.800.00 credited. UTR: 112233445566."
    result = p.parse(msg, auth)
    assert result.bank_code == "UNIONBANK"


def test_hsbc_parser():
    p = HsbcParser()
    auth = AuthResult(passed=True)
    msg = "From: alerts@hsbc.co.in\nAmount Rs.900.00 credited. UTR: 223344556677."
    result = p.parse(msg, auth)
    assert result.bank_code == "HSBC"


# ---------------------------------------------------------------------------
# Parser registry classification
# ---------------------------------------------------------------------------

def test_registry_classify_hdfc():
    codes = BANK_PARSER_REGISTRY.classify(
        "alerts@hdfcbank.com", "UPI Credit", HDFC_MSG)
    assert "HDFC" in codes


def test_registry_classify_unknown_fallback():
    codes = BANK_PARSER_REGISTRY.classify(
        "alerts@unknown.bank.in", "Hello", "Just a regular message")
    assert "UNKNOWN" not in codes  # fallback not in classify list
    assert codes == []


def test_registry_parse_automatic_hdfc():
    auth = AuthResult(passed=True)
    result = BANK_PARSER_REGISTRY.parse_automatic(
        "alerts@hdfcbank.com", "UPI Credit", HDFC_MSG, auth)
    assert result is not None
    assert result.bank_code == "HDFC"
    assert result.rejection_reason is None


def test_registry_parse_automatic_no_match():
    auth = AuthResult(passed=True)
    result = BANK_PARSER_REGISTRY.parse_automatic(
        "alerts@unknown.bank.in", "Hello world", "No banking content here.", auth)
    assert result is None or result.rejection_reason is not None


# ---------------------------------------------------------------------------
# Bank capability registry
# ---------------------------------------------------------------------------

def test_capability_registry_all_banks():
    caps = BANK_CAPABILITY_REGISTRY.all()
    for code in ["HDFC", "AXIS", "SLICE", "ICICI", "SBI", "KOTAK",
                 "INDUSIND", "IDFC", "EQUITAS", "UNIONBANK", "HSBC"]:
        assert code in caps
        cap = caps[code]
        assert cap.documented_email_available is True
        assert cap.parser_available is True
        # None production-certified until authentic evidence
        assert cap.production_certified is False
        assert cap.certification_status == "NOT_CERTIFIED"


def test_capability_registry_set_certified():
    BANK_CAPABILITY_REGISTRY.set_certified("HDFC")
    cap = BANK_CAPABILITY_REGISTRY.get("HDFC")
    assert cap.production_certified is True
    assert cap.certification_status == "CERTIFIED"


# ---------------------------------------------------------------------------
# OCR engine status (unavailable in runtime -> unsupported)
# ---------------------------------------------------------------------------

def test_ocr_engine_status():
    status = ocr_observer.engine_status()
    assert "primary" in status
    assert "fallback" in status
    # PaddleOCR/docTR not installed in this runtime
    assert status["ocr_acquisition_supported"] is False


def test_ocr_run_unavailable():
    result = ocr_observer.primary.run(b"fake-image-bytes")
    assert result.available is False
    assert result.error is not None


# ---------------------------------------------------------------------------
# DAACE observer ingestion (mocked DAACE)
# ---------------------------------------------------------------------------

def test_ingest_email_observation_matched(obs_setup):
    engine, m_id, acc_id, now_ts = obs_setup
    parsed = dict(
        bank_origin="HDFC", amount_minor=50000, currency="INR",
        utr_rrn="123456789012", recipient_vpa="merchant@okbank",
        timestamp=now_ts, subject="UPI Credit", daace_reference=None,
        order_reference=None,
    )
    auth = AuthResult(passed=True, dkim=True, spf=True, dmarc=True).to_dict()

    # Patch DAACE to simulate a successful deterministic match + certification.
    with patch.object(agentic_daace, "_lock_account"), \
         patch.object(agentic_daace, "ingest_bank_evidence") as mock_ingest, \
         patch.object(agentic_daace, "attempt_deterministic_match") as mock_match, \
         patch.object(agentic_daace, "certify_daace") as mock_certify, \
         patch.object(agentic_daace, "get_payment_verification_result") as mock_verify, \
         patch.object(agentic_daace, "close_daace") as mock_close, \
         patch("checkout.daace_observer_integration.enqueue_callback") as mock_enqueue, \
         patch("checkout.daace_observer_integration.callback_endpoint") as mock_endpoint:

        mock_ingest.return_value = {
            "evidence_id": "ev_" + secrets.token_hex(22),
            "state": "received",
            "matched_daace_id": None,
        }
        daace_id = "daace_" + secrets.token_hex(20)
        mock_match.return_value = {
            "daace_id": daace_id, "financially_verified": True,
            "payment_status": "PAID",
        }
        mock_certify.return_value = {
            "certificate_id": "cert_" + secrets.token_hex(20),
            "amount_paise": 50000, "signature": "sig", "key_id": "key",
        }
        mock_verify.return_value = {
            "financially_verified": True, "payment_status": "PAID",
            "merchant_id": m_id, "account_id": acc_id,
        }
        mock_close.return_value = {"daace_id": daace_id, "state": "CLOSED"}
        mock_enqueue.return_value = "cb_" + secrets.token_hex(22)
        mock_endpoint.return_value = MagicMock()

        result = ingest_email_observation(
            engine,
            connector_id="ocn_" + secrets.token_hex(16),
            merchant_id=m_id, account_id=acc_id,
            parsed=parsed, auth=auth, received_at=now_ts,
        )
    assert result["state"] == "matched"
    assert result["financially_verified"] is True
    assert result["matched_daace_id"] == daace_id


def test_ingest_email_observation_unmatched(obs_setup):
    engine, m_id, acc_id, now_ts = obs_setup
    parsed = dict(
        bank_origin="HDFC", amount_minor=50000, currency="INR",
        utr_rrn="123456789012", recipient_vpa="merchant@okbank",
        timestamp=now_ts, subject="UPI Credit",
    )
    auth = AuthResult(passed=False, reason="dkim_fail").to_dict()

    with patch.object(agentic_daace, "_lock_account"), \
         patch.object(agentic_daace, "ingest_bank_evidence") as mock_ingest, \
         patch.object(agentic_daace, "attempt_deterministic_match") as mock_match:

        mock_ingest.return_value = {
            "evidence_id": "ev_" + secrets.token_hex(22),
            "state": "received", "matched_daace_id": None,
        }
        mock_match.return_value = None

        result = ingest_email_observation(
            engine,
            connector_id="ocn_" + secrets.token_hex(16),
            merchant_id=m_id, account_id=acc_id,
            parsed=parsed, auth=auth, received_at=now_ts,
        )
    assert result["state"] == "rejected"
    assert result["rejection_reason"] == "auth_check_failed"
    assert result["matched_daace_id"] is None
    assert result["certified"] is False


def test_ingest_email_observation_rejects_debit(obs_setup):
    """Debit observations are rejected before DAACE ingestion (P0 2)."""
    engine, m_id, acc_id, now_ts = obs_setup
    auth = AuthResult(passed=True, dkim=True, spf=True, dmarc=True).to_dict()
    result = ingest_observer_evidence(
        engine,
        connector_id="ocn_" + secrets.token_hex(16),
        merchant_id=m_id, account_id=acc_id,
        bank_code="HDFC", bank_name="HDFC Bank",
        credit_debit="DEBIT",
        amount_paise=50000, currency="INR",
        rrn="123456789012", upi_id="merchant@okbank",
        account_identifier=None,
        transaction_timestamp=now_ts,
        remarks="UPI Debit",
        checkout_reference=None,
        sender_authentication=auth,
        evidence_provenance="email",
        is_real_time_notification=True,
        confidence=0.85,
        parser_version="1.0.0",
        authenticity_verified=True,
    )
    assert result["state"] == "rejected"
    assert result["rejection_reason"] == "not_credit"
    assert result["matched_daace_id"] is None
    assert result["certified"] is False


def test_ingest_email_observation_rejects_invalid_rrn(obs_setup):
    """Invalid RRN is rejected before DAACE ingestion (P0 2)."""
    engine, m_id, acc_id, now_ts = obs_setup
    parsed = dict(
        bank_origin="HDFC", amount_minor=50000, currency="INR",
        utr_rrn="short", recipient_vpa="merchant@okbank",
        timestamp=now_ts, subject="UPI Credit",
    )
    auth = AuthResult(passed=True, dkim=True, spf=True, dmarc=True).to_dict()
    result = ingest_email_observation(
        engine,
        connector_id="ocn_" + secrets.token_hex(16),
        merchant_id=m_id, account_id=acc_id,
        parsed=parsed, auth=auth, received_at=now_ts,
    )
    assert result["state"] == "rejected"
    assert result["rejection_reason"] == "invalid_rrn"


def test_ingest_ocr_extraction(obs_setup):
    engine, m_id, acc_id, now_ts = obs_setup
    extraction = dict(
        bank_code="AXIS", bank_name="Axis Bank",
        engine_used="paddleocr", amount_paise=75050, currency="INR",
        rrn="223344556677", upi_id="merchant@okbank",
        account_identifier="1234", transaction_timestamp=now_ts,
        credit_debit="CREDIT", remarks="UPI Credit",
        checkout_reference=None, evidence_digest="digest",
        authenticity_verified=True, receipt_image_hash="imghash",
        is_real_time_notification=True, confidence=0.9,
        parser_version="1.0.0",
    )
    auth = {"passed": True, "reason": "authorized_ocr_source"}

    with patch.object(agentic_daace, "_lock_account"), \
         patch.object(agentic_daace, "ingest_bank_evidence") as mock_ingest, \
         patch.object(agentic_daace, "attempt_deterministic_match") as mock_match, \
         patch.object(agentic_daace, "certify_daace"), \
         patch.object(agentic_daace, "get_payment_verification_result"), \
         patch.object(agentic_daace, "close_daace"), \
         patch("checkout.daace_observer_integration.enqueue_callback"), \
         patch("checkout.daace_observer_integration.callback_endpoint"):

        mock_ingest.return_value = {
            "evidence_id": "ev_" + secrets.token_hex(22), "state": "received",
            "matched_daace_id": None,
        }
        mock_match.return_value = None

        result = ingest_ocr_extraction(
            engine,
            connector_id="ocn_" + secrets.token_hex(16),
            merchant_id=m_id, account_id=acc_id,
            extraction=extraction, auth=auth,
        )
    assert result["state"] == "unmatched"
    assert result["financially_verified"] is False
    assert result["matched_daace_id"] is None


_HAS_POSTGRES = os.environ.get("AGENTIC_DATABASE_URL", "").startswith(("postgres://", "postgresql://"))


def _app_client(m_id, token):
    from fastapi.testclient import TestClient
    return TestClient(app)


def _auth_headers(m_id, engine, token):
    with engine.begin() as conn:
        conn.execute(merchants.update().where(merchants.c.id == m_id).values(token_hash=hashlib.sha256(token.encode()).hexdigest()))
    return {"Authorization": "Bearer " + token}


# ---------------------------------------------------------------------------
# API routes (TestClient) — discovery and health
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not _HAS_POSTGRES, reason="requires postgres AGENTIC_DATABASE_URL")
def test_api_discover(obs_setup):
    engine, m_id, acc_id, now_ts = obs_setup
    token = "a" * 43
    client = _app_client(m_id, token)
    _auth_headers(m_id, engine, token)
    resp = client.post("/api/v1/connectors/discover",
                       json={"email": "user@gmail.com"},
                       headers=_auth_headers(m_id, engine, token))
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["provider"] == "gmail"
    assert data["imap_host"] == "imap.gmail.com"


@pytest.mark.skipif(not _HAS_POSTGRES, reason="requires postgres AGENTIC_DATABASE_URL")
def test_api_observers_health(obs_setup):
    engine, m_id, acc_id, now_ts = obs_setup
    token = "a" * 43
    client = _app_client(m_id, token)
    resp = client.get("/api/v1/observers/health",
                      headers=_auth_headers(m_id, engine, token))
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert "ocr_engines" in data
    assert "ocr_acquisition_supported" in data
    assert "db_reachable" in data


@pytest.mark.skipif(not _HAS_POSTGRES, reason="requires postgres AGENTIC_DATABASE_URL")
def test_api_banks_capabilities(obs_setup):
    engine, m_id, acc_id, now_ts = obs_setup
    token = "a" * 43
    client = _app_client(m_id, token)
    resp = client.get("/api/v1/banks/capabilities",
                      headers=_auth_headers(m_id, engine, token))
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["total"] >= 11
    codes = {b["bank_code"] for b in data["banks"]}
    for code in ["HDFC", "AXIS", "SLICE", "ICICI", "SBI", "KOTAK", "INDUSIND",
                 "IDFC", "EQUITAS", "UNIONBANK", "HSBC"]:
        assert code in codes, code
    for b in data["banks"]:
        assert b["certification_status"] == "NOT_CERTIFIED"
