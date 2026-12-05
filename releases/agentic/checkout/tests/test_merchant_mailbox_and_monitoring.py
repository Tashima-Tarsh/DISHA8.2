import hashlib
from email.message import EmailMessage
from email.utils import formatdate
from types import SimpleNamespace

from cryptography.fernet import Fernet
from fastapi import HTTPException, Response
import pytest
from sqlalchemy import create_engine, select

from checkout import agentic_api, agentic_daace, aws_monitoring, email_test_pilot, merchant_mailbox
from checkout.agentic_storage import accounts, daace_bank_evidence, email_unassigned_credits, merchants, metadata, merchant_mailboxes, orders


@pytest.fixture
def request_context():
    engine = create_engine("sqlite://")
    metadata.create_all(engine)
    with engine.begin() as conn:
        for ident in ("first", "second"):
            conn.execute(merchants.insert().values(id=ident, name=ident, token_hash=ident))
            conn.execute(accounts.insert().values(
                id=ident + "-account", merchant_id=ident, vpa=ident + "@bank",
                bank="Bank", holder=ident, account_cipher="encrypted",
                mobile_cipher="encrypted", last4="1234", account_type="P2P",
            ))
    yield SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(
        engine=engine, account_cipher=Fernet(Fernet.generate_key()),
    )))
    engine.dispose()


def test_mailbox_consent_is_tenant_bound_and_single_use(request_context, monkeypatch):
    m = merchant_mailbox
    data = m.EmailAssociation(email="first@example.com")
    with pytest.raises(HTTPException) as forbidden:
        m.associate_email(request_context, "second", "first-account", data)
    assert forbidden.value.status_code == 404
    m.associate_email(request_context, "first", "first-account", data)
    monkeypatch.setenv("MERCHANT_GOOGLE_OAUTH_CLIENT_ID", "synthetic-client")
    monkeypatch.setenv("MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET", "synthetic-secret")
    monkeypatch.setattr(m, "_token", lambda **kwargs: {
        "scope": m._SCOPE, "refresh_token": "synthetic-refresh", "access_token": "synthetic-access",
    })
    monkeypatch.setattr(m, "_check_email", lambda access, email: email == "first@example.com")
    response = Response()
    m.authorize(request_context, response, "first", "first-account")
    state = response.headers["set-cookie"].split("=", 1)[1].split(";", 1)[0]
    request_context.cookies = {m._COOKIE: "unrelated-browser"}
    assert "authorization-failed" in m.google_callback(request_context, state, "code").headers["location"]
    request_context.cookies = {m._COOKIE: state}
    assert "mailbox=connected" in m.google_callback(request_context, state, "code").headers["location"]
    assert "authorization-failed" in m.google_callback(request_context, state, "code").headers["location"]
    with request_context.app.state.engine.connect() as conn:
        mailbox = conn.execute(select(merchant_mailboxes)).mappings().one()
    assert "synthetic-refresh" not in mailbox["refresh_cipher"]
    assert mailbox["merchant_id"] == "first"
    assert mailbox["verifier_cipher"] is None
    assert hashlib.sha256(state.encode()).hexdigest() != mailbox["state_digest"]


def test_reference_checkout_requires_successful_poll_for_the_selected_account(request_context, monkeypatch):
    account_id = "first-account"
    order = agentic_api.OrderInput.model_construct(account_id=account_id, amount_minor=1000)
    reference = order.model_copy(update={"reference_checkout": True})
    monkeypatch.delenv("DISHA_ENV", raising=False)
    for key in ("MERCHANT_GOOGLE_OAUTH_CLIENT_ID", "MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET", "MERCHANT_GOOGLE_BANK_SENDERS"):
        monkeypatch.delenv(key, raising=False)
    agentic_api.create_order(request_context, "first", order)
    with pytest.raises(HTTPException) as unavailable:
        agentic_api.create_order(request_context, "first", reference)
    assert unavailable.value.status_code == 503

    monkeypatch.setenv("MERCHANT_GOOGLE_OAUTH_CLIENT_ID", "synthetic-client")
    monkeypatch.setenv("MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET", "synthetic-secret")
    monkeypatch.setenv("MERCHANT_GOOGLE_BANK_SENDERS", "credit@bank.example")
    mailbox = merchant_mailbox.EmailAssociation(email="first@example.com")
    merchant_mailbox.associate_email(request_context, "first", account_id, mailbox)
    engine = request_context.app.state.engine
    for status in (None, "MAILBOX_CHECK_UNAVAILABLE", "MAILBOX_IDENTITY_MISMATCH"):
        with engine.begin() as conn:
            conn.execute(merchant_mailboxes.update().values(
                connected_at=1, refresh_cipher="synthetic-refresh", last_poll_status=status,
            ))
        with pytest.raises(HTTPException) as unready:
            agentic_api.create_order(request_context, "first", order)
        assert unready.value.status_code == 409
    with engine.begin() as conn:
        assert len(conn.scalars(select(orders.c.id)).all()) == 1
        conn.execute(merchant_mailboxes.update().values(last_poll_status="NO_AUTHENTICATED_BANK_ALERT"))
    result = agentic_api.create_order(request_context, "first", reference)
    assert result["payment_reference"]


def test_telemetry_uses_reported_currency_and_fails_closed(monkeypatch):
    def amount(value, currency):
        return {"Total": {"UnblendedCost": {"Amount": value, "Unit": currency}}}
    assert aws_monitoring._amount([amount("10.25", "AUD"), amount("-2", "AUD")]) == (8.25, "AUD")
    with pytest.raises(ValueError):
        aws_monitoring._amount([amount("10.25", "AUD"), amount("-2", "USD")])
    with pytest.raises(ValueError):
        aws_monitoring._amount([])
    monkeypatch.delenv("DISHA_AWS_MONITORING_ROLE_ARN", raising=False)
    with pytest.raises(ValueError, match="Monitoring role"):
        aws_monitoring._session()

def test_spf_and_dmarc_must_be_covered_by_trusted_receiver_seal(monkeypatch):
    receiver = {
        "instance": 1, "as-domain": b"google.com", "ams-domain": b"google.com",
        "aar-value": b"i=1; mx.google.com; spf=pass smtp.mailfrom=bounce.bank.example; dmarc=pass header.from=bank.example",
    }
    monkeypatch.setattr(merchant_mailbox.dkim, "arc_verify", lambda *a, **k: (b"pass", [receiver], "ok"))
    assert merchant_mailbox._receiver_authentication(b"synthetic-message", "bank.example")
    assert not merchant_mailbox._receiver_authentication(b"synthetic-message", "another.example")
    receiver["as-domain"] = b"attacker.example"
    assert not merchant_mailbox._receiver_authentication(b"synthetic-message", "bank.example")


def test_merchant_worker_records_one_non_financial_observation(request_context, monkeypatch):
    m = merchant_mailbox
    m.associate_email(request_context, "first", "first-account", m.EmailAssociation(email="first@example.com"))
    with request_context.app.state.engine.begin() as conn:
        conn.execute(merchant_mailboxes.update().values(
            refresh_cipher=m._cipher(request_context, "synthetic-refresh"),
        ))
    monkeypatch.setattr(m, "_token", lambda **kwargs: {"access_token": "synthetic-access"})
    monkeypatch.setattr(m, "_check_email", lambda *args: True)
    def alert(access, email, vpa, last4):
        assert (email, vpa) == ("first@example.com", "first@bank")
        return "AUTHENTICATED_BANK_ALERT", [{
            "reference": "123456789012", "amount_minor": 101,
            "message_digest": "a" * 64, "sent_at": 20,
        }]
    monkeypatch.setattr(m, "_check_bank_alert", alert)
    for _ in range(2):
        m.poll_merchant_mailbox(request_context.app)
        with request_context.app.state.engine.begin() as conn:
            conn.execute(merchant_mailboxes.update().values(next_poll_at=0))
    with request_context.app.state.engine.connect() as conn:
        observation = conn.execute(select(email_unassigned_credits)).mappings().one()
        assert observation["account_id"] == "first-account"
        assert conn.execute(select(daace_bank_evidence)).first() is None


def test_one_bank_email_requires_exact_checkout_reference_before_verified_callback(request_context, monkeypatch):
    m = merchant_mailbox
    engine = request_context.app.state.engine
    m.associate_email(request_context, "first", "first-account", m.EmailAssociation(email="first@example.com"))
    with engine.begin() as conn:
        collection = agentic_daace.create_daace(conn, merchant_id="first", account_id="first-account", amount_paise=101)
        agentic_daace.record_signal(conn, daace_id=collection["id"], event="copy_successful")
        conn.execute(merchant_mailboxes.update().values(refresh_cipher=m._cipher(request_context, "synthetic-refresh")))

    monkeypatch.setattr(m, "_token", lambda **kwargs: {"access_token": "synthetic-access"})
    monkeypatch.setattr(m, "_check_email", lambda *args: True)
    parsed = {
        "reference": "987654321012", "amount_minor": 101,
        "message_digest": "b" * 64, "sent_at": agentic_daace.now(),
        "daace_reference": "DISHA-000000000000",
    }
    monkeypatch.setattr(m, "_check_bank_alert", lambda *args: ("AUTHENTICATED_BANK_ALERT", [parsed]))
    callbacks = []
    monkeypatch.setattr(email_test_pilot, "finalize_daace", lambda *args, **kwargs: callbacks.append(kwargs))

    m.poll_merchant_mailbox(request_context.app)
    with engine.begin() as conn:
        assert not agentic_daace.get_payment_verification_result(conn, collection["id"])["financially_verified"]
        conn.execute(merchant_mailboxes.update().values(next_poll_at=0))
    assert callbacks == []

    parsed["daace_reference"] = collection["public_identity"]
    m.poll_merchant_mailbox(request_context.app)
    with engine.connect() as conn:
        verification = agentic_daace.get_payment_verification_result(conn, collection["id"])
        assert verification["financially_verified"] is True
        assert verification["payment_status"] == "PAID"
        assert verification["bank_rrn"] == parsed["reference"]
    assert callbacks == [{"expected_daace": collection["id"], "merchant_destination_only": True}]


def test_bank_parser_requires_exact_vpa_and_signed_daace_note(monkeypatch):
    monkeypatch.setattr(email_test_pilot.dkim.DKIM, "verify", lambda *args, **kwargs: True)
    msg = EmailMessage()
    msg["From"], msg["To"] = "credit@bank.example", "first@example.com"
    msg["Date"], msg["Subject"] = formatdate(usegmt=True), "UPI credit"
    msg["DKIM-Signature"] = "d=bank.example; h=from:to:date:subject; b=fixture"
    msg.set_content("UPI credited with INR 1.01. receiving VPA: first@bank; RRN: 987654321012.\nRemarks: DISHA-001122334455")
    args = (msg.as_bytes(), "first@example.com", "credit@bank.example")
    assert email_test_pilot.parse_verified_message(*args, "first@bank", "1234", require_vpa=True)[
        "daace_reference"
    ] == "DISHA-001122334455"
    assert email_test_pilot.parse_verified_message(*args, "second@bank", "1234", require_vpa=True) is None
