"""Tenant-bound Gmail consent and read-only connectivity checks."""
import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import secrets
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request as OutboundRequest, build_opener

import dkim
from cryptography.fernet import InvalidToken
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from checkout import agentic_daace
from checkout.agentic_api import BankNotificationEmail, Merchant
from checkout.agentic_settle import settle_bank_reference_checkout
from checkout.agentic_storage import accounts, email_unassigned_credits, merchant_mailboxes as mailboxes, orders, reference_checkout_orders

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["merchant-email-observer"])
_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
_CALLBACK = "https://merchant.disha8-2.thenitishkr.in/api/merchant/email-observer/google/callback"
_PORTAL = "https://disha8-2.thenitishkr.in/merchant-portal"
_COOKIE = "__Secure-disha-mailbox-consent"
_COOKIE_PATH = "/api/merchant/email-observer/google/callback"


class EmailAssociation(BaseModel):
    email: BankNotificationEmail


def _key(identity, account_id):
    return (mailboxes.c.merchant_id == identity, mailboxes.c.account_id == account_id)


def _owned(conn, identity, account_id):
    if conn.scalar(select(accounts.c.id).where(
        accounts.c.merchant_id == identity, accounts.c.id == account_id,
    ).with_for_update()) is None:
        raise HTTPException(404, "UPI account not found")


def _credentials():
    ident, secret = (os.getenv(key, "").strip() for key in (
        "MERCHANT_GOOGLE_OAUTH_CLIENT_ID", "MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET",
    ))
    if not ident or not secret:
        raise HTTPException(503, "Gmail authorization is not configured")
    return {"client_id": ident, "client_secret": secret}


def require_observer_ready(conn, identity, account_id):
    if not _observer_configured():
        raise HTTPException(503, "Gmail payment observation is not configured")
    ready = conn.scalar(select(mailboxes.c.last_poll_status).where(
        *_key(identity, account_id),
        mailboxes.c.connected_at.is_not(None),
        mailboxes.c.refresh_cipher.is_not(None),
    ).with_for_update())
    if ready not in ("AUTHENTICATED_BANK_ALERT", "NO_AUTHENTICATED_BANK_ALERT"):
        raise HTTPException(409, "Connect Gmail and wait for a successful observer check before creating a checkout")


def _observer_configured():
    return all(os.getenv(key, "").strip() for key in (
        "MERCHANT_GOOGLE_OAUTH_CLIENT_ID", "MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET", "MERCHANT_GOOGLE_BANK_SENDERS",
    ))


def _cipher(request, value):
    return request.app.state.account_cipher.encrypt(value.encode()).decode()


def _plain(request, value):
    return request.app.state.account_cipher.decrypt(value.encode()).decode()


def _digest(state):
    return hashlib.sha256(state.encode()).hexdigest()


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _google(url, *, data=None, access=None, response_limit=65536):
    headers = {"Accept": "application/json"}
    if access:
        headers["Authorization"] = f"Bearer {access}"
    request = OutboundRequest(url, data=urlencode(data).encode() if data else None, headers=headers)
    with build_opener(_NoRedirect()).open(request, timeout=8) as response:
        body = response.read(response_limit + 1)
        if len(body) > response_limit:
            raise ValueError("Google API response exceeded the size limit")
        return json.loads(body)


def _token(**params):
    return _google("https://oauth2.googleapis.com/token", data={**_credentials(), **params})


def _check_email(access, expected_email):
    profile = _google("https://gmail.googleapis.com/gmail/v1/users/me/profile", access=access)
    return profile.get("emailAddress", "").casefold() == expected_email


def _receiver_authentication(raw, bank_domain):
    """Accept SPF and DMARC only from a verified, final Google receiver seal."""
    status, chain, _ = dkim.arc_verify(raw, timeout=3)
    if status != b"pass" or not chain:
        return False
    receiver = max(chain, key=lambda item: item["instance"])
    if receiver.get("as-domain") != b"google.com" or receiver.get("ams-domain") != b"google.com":
        return False
    fields = receiver["aar-value"].decode("ascii", errors="replace").split(";")
    if len(fields) < 3 or fields[1].strip().lower() != "mx.google.com":
        return False
    results = [field.strip().lower() for field in fields[2:]]
    spf = [field for field in results if re.match(r"^spf\s*=", field)]
    dmarc = [field for field in results if re.match(r"^dmarc\s*=", field)]
    domain = re.escape(bank_domain)
    return (
        len(spf) == len(dmarc) == 1
        and bool(re.match(r"^spf\s*=\s*pass(?:\s|$)", spf[0]))
        and bool(re.match(r"^dmarc\s*=\s*pass(?:\s|$)", dmarc[0]))
        and bool(re.search(r"(?:^|\s)header\.from=" + domain + r"(?:\s|$)", dmarc[0]))
    )


def _check_bank_alert(access, email, vpa, last4):
    """Inspect a bounded set of recent notifications per configured sender."""
    from checkout.email_test_pilot import parse_verified_message

    senders = sorted({
        sender.strip().lower() for sender in os.getenv("MERCHANT_GOOGLE_BANK_SENDERS", "").split(",")
        if re.fullmatch(r"[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", sender.strip())
    })[:3]
    if not senders:
        return "BANK_SENDERS_NOT_CONFIGURED", []
    alerts = []
    for sender in senders:
        params = urlencode({"q": f"from:{sender} newer_than:7d", "maxResults": 5})
        listed = _google("https://gmail.googleapis.com/gmail/v1/users/me/messages?" + params, access=access)
        for message in listed.get("messages", [])[:5]:
            ident = message.get("id", "")
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", ident):
                continue
            result = _google(
                f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{ident}?format=raw", access=access,
            )
            encoded = result.get("raw", "")
            if not encoded or len(encoded) > 60000:
                continue
            raw = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
            parsed = parse_verified_message(raw, email, sender, vpa, last4, require_vpa=True)
            if parsed and _receiver_authentication(raw, sender.rsplit("@", 1)[1]):
                now = int(time.time())
                received = int(result["internalDate"]) // 1000
                if now - 7 * 86400 <= received <= now + 60 and abs(received - parsed["sent_at"]) <= 300:
                    alerts.append(parsed)
    return ("AUTHENTICATED_BANK_ALERT" if alerts else "NO_AUTHENTICATED_BANK_ALERT"), alerts


@router.put("/merchant/upi-accounts/{account_id}/email")
def associate_email(request: Request, identity: Merchant, account_id: str, item: EmailAssociation):
    email = item.email
    try:
        with request.app.state.engine.begin() as conn:
            _owned(conn, identity, account_id)
            old = conn.scalar(select(mailboxes.c.email).where(*_key(identity, account_id)))
            if old is None:
                conn.execute(mailboxes.insert().values(
                    account_id=account_id, merchant_id=identity, email=email,
                ))
            elif old != email:
                conn.execute(mailboxes.update().where(*_key(identity, account_id)).values(
                    email=email, refresh_cipher=None, connected_at=None, last_checked_at=None,
                    next_poll_at=0, last_poll_status=None,
                    state_digest=None, state_expires=None, verifier_cipher=None,
                ))
    except IntegrityError:
        raise HTTPException(409, "Email is already associated with another UPI account") from None
    return {"associated_email": email}


@router.post("/merchant/upi-accounts/{account_id}/email/google")
def authorize(request: Request, response: Response, identity: Merchant, account_id: str):
    credentials = _credentials()
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    expires = int(time.time()) + 600
    with request.app.state.engine.begin() as conn:
        _owned(conn, identity, account_id)
        email = conn.scalar(select(mailboxes.c.email).where(*_key(identity, account_id)))
        if email is None:
            raise HTTPException(409, "Associate a bank notification email first")
        conn.execute(mailboxes.update().where(*_key(identity, account_id)).values(
            state_digest=_digest(state), state_expires=expires, verifier_cipher=_cipher(request, verifier),
        ))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    response.set_cookie(_COOKIE, state, max_age=600, secure=True, httponly=True,
                        samesite="lax", path=_COOKIE_PATH)
    response.headers["Cache-Control"] = "no-store"
    params = {
        "client_id": credentials["client_id"], "redirect_uri": _CALLBACK, "response_type": "code",
        "scope": _SCOPE, "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        "access_type": "offline", "prompt": "consent select_account", "login_hint": email,
    }
    return {"authorization_url": "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)}


@router.get("/merchant/email-observer/google/callback")
def google_callback(request: Request, state: str = "", code: str = ""):
    def result(status):
        response = RedirectResponse(f"{_PORTAL}?mailbox={status}", status_code=303)
        response.delete_cookie(_COOKIE, path=_COOKIE_PATH, secure=True, httponly=True, samesite="lax")
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    cookie = request.cookies.get(_COOKIE, "")
    if (
        not code or not re.fullmatch(r"[A-Za-z0-9_-]{43}", state)
        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", cookie)
        or not secrets.compare_digest(state, cookie)
    ):
        return result("authorization-failed")
    engine = request.app.state.engine
    with engine.begin() as conn:
        row = conn.execute(mailboxes.update().where(
            mailboxes.c.state_digest == _digest(state), mailboxes.c.state_expires > int(time.time()),
        ).values(state_digest=None, state_expires=None).returning(
            mailboxes.c.account_id, mailboxes.c.merchant_id, mailboxes.c.email, mailboxes.c.verifier_cipher,
        )).mappings().first()
    if not row or not row["verifier_cipher"]:
        return result("authorization-failed")
    try:
        token = _token(grant_type="authorization_code", code=code, redirect_uri=_CALLBACK,
                       code_verifier=_plain(request, row["verifier_cipher"]))
        if _SCOPE not in token.get("scope", "").split() or not token.get("refresh_token"):
            return result("authorization-failed")
        if not _check_email(token["access_token"], row["email"]):
            return result("email-mismatch")
    except (URLError, OSError, ValueError, KeyError, InvalidToken, HTTPException):
        return result("authorization-failed")
    now = int(time.time())
    with engine.begin() as conn:
        changed = conn.execute(mailboxes.update().where(
            *_key(row["merchant_id"], row["account_id"]),
            mailboxes.c.email == row["email"], mailboxes.c.verifier_cipher == row["verifier_cipher"],
        ).values(refresh_cipher=_cipher(request, token["refresh_token"]), verifier_cipher=None,
                 connected_at=now, last_checked_at=now, next_poll_at=0, last_poll_status=None)).rowcount
    return result("connected" if changed else "authorization-failed")


@router.post("/merchant/upi-accounts/{account_id}/email/check")
def check_mailbox(request: Request, identity: Merchant, account_id: str):
    engine = request.app.state.engine
    with engine.connect() as conn:
        row = conn.execute(select(mailboxes, accounts.c.vpa, accounts.c.last4).join(
            accounts, (accounts.c.id == mailboxes.c.account_id) &
            (accounts.c.merchant_id == mailboxes.c.merchant_id),
        ).where(*_key(identity, account_id))).mappings().first()
    if not row or not row["refresh_cipher"]:
        raise HTTPException(409, "Authorize Gmail before checking connectivity")
    try:
        token = _token(grant_type="refresh_token", refresh_token=_plain(request, row["refresh_cipher"]))
        if not _check_email(token["access_token"], row["email"]):
            raise ValueError("Mailbox identity mismatch")
    except (URLError, OSError, ValueError, KeyError, InvalidToken):
        raise HTTPException(502, "Mailbox check failed. Reconnect Gmail and retry.") from None
    try:
        bank_alert, _ = _check_bank_alert(token["access_token"], row["email"], row["vpa"], row["last4"])
    except (URLError, OSError, ValueError, KeyError, dkim.DKIMException):
        bank_alert = "BANK_ALERT_CHECK_UNAVAILABLE"
    checked_at = int(time.time())
    with engine.begin() as conn:
        updated = conn.execute(mailboxes.update().where(
            *_key(identity, account_id), mailboxes.c.refresh_cipher == row["refresh_cipher"],
        ).values(last_checked_at=checked_at)).rowcount
    if not updated:
        raise HTTPException(409, "Mailbox association changed during the check")
    return {"connected": True, "last_checked_at": checked_at, "bank_alert": bank_alert}


@router.delete("/merchant/upi-accounts/{account_id}/email", status_code=204)
def disconnect(request: Request, identity: Merchant, account_id: str):
    with request.app.state.engine.begin() as conn:
        _owned(conn, identity, account_id)
        conn.execute(mailboxes.update().where(*_key(identity, account_id)).values(
            refresh_cipher=None, connected_at=None, last_checked_at=None,
            next_poll_at=0, last_poll_status=None,
            state_digest=None, state_expires=None, verifier_cipher=None,
        ))


def _verified_daace(conn, row, parsed, received_at):
    """Only an exact bank-signed checkout reference may enter canonical verification."""
    reference = parsed.get("daace_reference")
    if not reference:
        return None
    owner = agentic_daace.active_owner(conn, row["account_id"])
    if not owner:
        return None
    instance = agentic_daace.get_daace(conn, owner)
    if (
        not instance or instance["terminal"] or instance["merchant_id"] != row["merchant_id"]
        or instance["public_identity"] != reference or instance["amount_paise"] != parsed["amount_minor"]
    ):
        return None
    if instance["state"] == "CREDIT_MATCHED" and instance["financially_verified"]:
        return owner if instance["bank_rrn"] == parsed["reference"] else None
    if (
        instance["state"] not in {"COPIED", "OBSERVING", "DISPATCHED"}
        or not instance["first_copy_at"] or not instance["observation_window_ends_at"]
        or not instance["first_copy_at"] <= parsed["sent_at"] <= instance["observation_window_ends_at"]
        or parsed["sent_at"] > received_at
    ):
        return None
    evidence = agentic_daace.ingest_bank_evidence(
        conn, event_id=parsed["message_digest"], account_id=row["account_id"],
        amount_paise=parsed["amount_minor"], currency="INR", rrn=parsed["reference"],
        bank_credit_timestamp=parsed["sent_at"], observer_ingestion_timestamp=received_at,
        evidence_digest=parsed["message_digest"],
    )
    if evidence["state"] == "duplicate":
        return None
    matched = agentic_daace.attempt_deterministic_match(conn, evidence["evidence_id"])
    if matched and matched["daace_id"] == owner and matched.get("financially_verified") is True:
        return owner
    return None


_POLL_SECONDS = 120


def poll_merchant_mailbox(app):
    """Claim one due mailbox and route only an exact checkout match to DAACE."""
    engine = app.state.engine
    now = int(time.time())
    with engine.begin() as conn:
        row = conn.execute(select(mailboxes, accounts.c.vpa, accounts.c.last4).join(
            accounts, (accounts.c.id == mailboxes.c.account_id) &
            (accounts.c.merchant_id == mailboxes.c.merchant_id),
        ).where(
            mailboxes.c.refresh_cipher.is_not(None), mailboxes.c.next_poll_at <= now,
        ).order_by(mailboxes.c.next_poll_at, mailboxes.c.account_id).limit(1).with_for_update(
            of=mailboxes, skip_locked=True,
        )).mappings().first()
        if row is None:
            return
        active_reference_checkout = conn.scalar(select(orders.c.id).join(
            reference_checkout_orders, reference_checkout_orders.c.order_id == orders.c.id,
        ).where(orders.c.account_id == row["account_id"], orders.c.merchant_id == row["merchant_id"],
                orders.c.expires > now, orders.c.status.in_(("AWAITING_PAYMENT", "PENDING"))).limit(1))
        active_checkout = active_reference_checkout or agentic_daace.active_owner(conn, row["account_id"])
        conn.execute(mailboxes.update().where(*_key(row["merchant_id"], row["account_id"])).values(
            next_poll_at=now + (8 if active_checkout else _POLL_SECONDS),
        ))
    alerts = []
    try:
        refresh = app.state.account_cipher.decrypt(row["refresh_cipher"].encode()).decode()
        token = _token(grant_type="refresh_token", refresh_token=refresh)
        if not _check_email(token["access_token"], row["email"]):
            status = "MAILBOX_IDENTITY_MISMATCH"
        else:
            status, alerts = _check_bank_alert(token["access_token"], row["email"], row["vpa"], row["last4"])
    except (URLError, OSError, ValueError, KeyError, InvalidToken, HTTPException, dkim.DKIMException):
        status = "MAILBOX_CHECK_UNAVAILABLE"

    verified = None
    received_at = int(time.time())
    with engine.begin() as conn:
        if any(alert.get("daace_reference") or alert.get("order_reference") for alert in alerts):
            agentic_daace._lock_account(conn, row["account_id"])
        current = conn.execute(select(mailboxes.c.email, mailboxes.c.refresh_cipher, accounts.c.vpa).join(
            accounts, (accounts.c.id == mailboxes.c.account_id) &
            (accounts.c.merchant_id == mailboxes.c.merchant_id),
        ).where(*_key(row["merchant_id"], row["account_id"])).with_for_update(of=mailboxes)).first()
        if current is None or tuple(current) != (row["email"], row["refresh_cipher"], row["vpa"]):
            return
        for parsed in alerts:
            if conn.dialect.name == "postgresql":
                from sqlalchemy.dialects.postgresql import insert
            elif conn.dialect.name == "sqlite":
                from sqlalchemy.dialects.sqlite import insert
            else:
                raise RuntimeError("Unsupported observation database")
            conn.execute(insert(email_unassigned_credits).values(
                account_id=row["account_id"], reference=parsed["reference"],
                config_version=_digest(row["refresh_cipher"]), amount_minor=parsed["amount_minor"],
                message_digest=parsed["message_digest"], sent_at=parsed["sent_at"], observed_at=now,
            ).on_conflict_do_nothing())
            if parsed.get("order_reference"):
                settle_bank_reference_checkout(conn, merchant_id=row["merchant_id"],
                    account_id=row["account_id"], upi_id=row["vpa"], alert=parsed, now=received_at)
            else:
                verified = _verified_daace(conn, row, parsed, received_at) or verified
        conn.execute(mailboxes.update().where(*_key(row["merchant_id"], row["account_id"])).values(
            last_poll_status=status,
        ))
    if verified:
        from checkout.email_test_pilot import finalize_daace
        finalize_daace(engine, row["account_id"], received_at,
                       expected_daace=verified, merchant_destination_only=True)


async def merchant_mailbox_loop(app, stopped):
    # Without the approved sender configuration, leave background polling disabled.
    if not _observer_configured():
        return
    while not stopped.is_set():
        try:
            await asyncio.to_thread(poll_merchant_mailbox, app)
        except (SQLAlchemyError, agentic_daace.DaaceError):
            log.warning("Merchant mailbox observation processing unavailable")
        try:
            await asyncio.wait_for(stopped.wait(), timeout=2)
        except TimeoutError:
            pass
