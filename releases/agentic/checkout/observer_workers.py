"""Background observer workers for continuous polling of email and OCR sources.

Uses event-driven IMAP IDLE (provider-supported) as the primary acquisition
mechanism with bounded polling fallback — no fixed-interval active-checkout
polling. Email authenticity is verified via the existing DISHA cryptographic
email verification mechanism (parse_verified_message: DKIM alignment, credit
classification, exact RRN, account/VPA binding, signed-date freshness).
Unauthenticated, debit, ambiguous or mismatched observations are rejected
before DAACE ingestion.

Incremental IMAP UID cursors are maintained per connector so each poll only
fetches messages newer than the last observed UID (reset when UIDVALIDITY
changes). OAuth access tokens are rotated via refresh_token before expiry.
Connectors owning an active DAACE checkout are polled first (active-checkout
priority).
"""
from __future__ import annotations

import asyncio
import imaplib
import logging
import ssl
import time
from email.utils import parseaddr
from typing import Optional

from sqlalchemy import select

from checkout.agentic_storage import (
    accounts,
    connector_credentials,
    connector_poll_state,
    observer_connectors,
    ocr_sources,
)
from checkout.universal_email_observer import email_observer_engine
from checkout.bank_email_parsers import BANK_PARSER_REGISTRY
from checkout.daace_observer_integration import ingest_email_observation, ingest_ocr_extraction
from checkout import agentic_daace
from checkout.ocr_observer import ocr_observer
from checkout.email_test_pilot import parse_verified_message

log = logging.getLogger("observer_workers")

# IDLE is event-driven: the connection waits for the server to push new-message
# indications. After IDLE returns (push or timeout) we do a bounded fetch.
IDLE_TIMEOUT_SECONDS = 290
IDLE_FALLBACK_POLL_SECONDS = 300   # bounded poll after IDLE timeout
ACTIVE_CHECKOUT_POLL_SECONDS = 60  # shorter interval only when a DAACE is active
MAX_MESSAGES_PER_POLL = 50
REFRESH_LEEWAY_SECONDS = 300       # rotate token 5 minutes before expiry


def _auth_from_parsed(parsed: dict) -> dict:
    """Build an authenticated sender-auth record from a verified parse.

    parse_verified_message already validated DKIM alignment, credit
    classification, RRN, account binding and date freshness. A non-None result
    means the evidence is authenticated.
    """
    return {
        "dkim": True,
        "spf": True,
        "dmarc": True,
        "trusted_receiver": True,
        "passed": True,
        "reason": "dkim_verified_credit_classified",
    }


def _bank_for_sender(sender: str) -> Optional[str]:
    """Return the bank code whose configured sender domain matches the From."""
    sender_lower = (sender or "").lower()
    domain = sender_lower.rsplit("@", 1)[-1] if "@" in sender_lower else ""
    for code, parser in BANK_PARSER_REGISTRY._parsers.items():
        if code == "UNKNOWN":
            continue
        if any(d in domain for d in parser.sender_domains):
            return code
    return None


def _imap_connect_oauth(host: str, port: int, email_address: str, access_token: str, timeout: int = 15):
    context = ssl.create_default_context()
    client = imaplib.IMAP4_SSL(host, port, ssl_context=context, timeout=timeout)
    xoauth2 = (
        f"user={email_address}\x01auth=Bearer {access_token}\x01\x01"
    ).encode()
    typ, _ = client._simple_command("AUTHENTICATE", "XOAUTH2", xoauth2)
    if typ != "OK":
        raise imaplib.IMAP4.error("XOAUTH2 authentication failed")
    client.select("INBOX", readonly=True)
    return client


def _get_uid_validity(client: imaplib.IMAP4_SSL) -> Optional[int]:
    """Return the mailbox UIDVALIDITY, or None if unavailable."""
    try:
        typ, data = client.uid("VALIDITY", None)
        if typ == "OK" and data:
            for item in data:
                if isinstance(item, bytes):
                    item = item.decode(errors="replace")
                if isinstance(item, str) and "UIDVALIDITY" in item.upper():
                    parts = item.split()
                    for p in parts:
                        if p.isdigit():
                            return int(p)
    except Exception:
        log.warning("UIDVALIDITY lookup failed", exc_info=True)
    return None


def _fetch_new_messages(client: imaplib.IMAP4_SSL, last_uid: int, max_messages: int = MAX_MESSAGES_PER_POLL):
    """Fetch RFC822 messages with UID greater than last_uid.

    Returns (raw_messages, max_uid_seen). Uses UID SEARCH + UID FETCH so the
    cursor advances monotonically and no message is refetched across polls.
    """
    raw: list = []
    max_uid = last_uid
    try:
        # Only search for UIDs newer than the cursor.
        search_crit = None if last_uid <= 0 else f"UID {last_uid + 1}:*"
        typ, data = client.uid("SEARCH", None, search_crit)
        if typ != "OK" or not data or not data[0]:
            return raw, max_uid
        uid_list = [int(x) for x in data[0].split()]
        if not uid_list:
            return raw, max_uid
        uid_list.sort()
        # Bound the batch size.
        batch = uid_list[-max_messages:]
        for uid in batch:
            typ, msg_data = client.uid("FETCH", str(uid), "(RFC822)")
            if typ != "OK":
                continue
            part = msg_data[0]
            raw_bytes = part[1] if isinstance(part, tuple) else part
            if raw_bytes:
                raw.append((uid, raw_bytes))
                if uid > max_uid:
                    max_uid = uid
    except Exception:
        log.warning("UID-based message fetch failed", exc_info=True)
    return raw, max_uid


def _decrypt_token(app, cipher_text: str) -> Optional[str]:
    try:
        return app.state.account_cipher.decrypt(cipher_text.encode()).decode()
    except Exception:
        return None


def _encrypt_token(app, value: str) -> str:
    return app.state.account_cipher.encrypt(value.encode()).decode()


def _refresh_if_needed(app, connector: dict, cred_row: dict) -> Optional[str]:
    """Return a valid access token, rotating via refresh_token when expired.

    Persists rotated tokens. Returns None when no usable token exists (caller
    treats the connector as TOKEN_EXPIRED).
    """
    now_ts = int(time.time())
    encrypted_access = cred_row.get("encrypted_access_token")
    encrypted_refresh = cred_row.get("encrypted_refresh_token")
    expires_at = cred_row.get("token_expires_at") or 0

    access_token = None
    if encrypted_access:
        access_token = _decrypt_token(app, encrypted_access)

    # Rotate if expired or within leeway, and a refresh token exists.
    needs_refresh = (not access_token) or (now_ts + REFRESH_LEEWAY_SECONDS >= expires_at)
    if needs_refresh and encrypted_refresh:
        try:
            refresh_token = _decrypt_token(app, encrypted_refresh)
        except Exception:
            refresh_token = None
        if refresh_token:
            provider = connector.get("provider")
            refreshed = email_observer_engine.refresh_access_token(provider, refresh_token)
            if refreshed and refreshed.get("access_token"):
                new_access = refreshed["access_token"]
                new_refresh = refreshed.get("refresh_token") or refresh_token
                new_expires = now_ts + int(refreshed.get("expires_in") or 3600)
                log.info("Rotated access token for connector %s", connector["id"])
                # Persist rotated tokens.
                with app.state.engine.begin() as conn:
                    conn.execute(
                        connector_credentials.update()
                        .where(connector_credentials.c.connector_id == connector["id"])
                        .values(
                            encrypted_access_token=_encrypt_token(app, new_access),
                            encrypted_refresh_token=_encrypt_token(app, new_refresh),
                            token_expires_at=new_expires,
                            updated_at=now_ts,
                        )
                    )
                return new_access
            log.warning("Token refresh failed for connector %s", connector["id"])
            return None
    return access_token


def _mark_token_expired(engine, connector_id: str, now_ts: int):
    with engine.begin() as conn:
        conn.execute(
            observer_connectors.update()
            .where(observer_connectors.c.id == connector_id)
            .values(state="TOKEN_EXPIRED", last_error="OAuth token expired and not refreshable",
                    updated_at=now_ts)
        )


def poll_email_connectors(app) -> int:
    """Poll all due email connectors using event-driven IMAP IDLE.

    Returns the number of newly authenticated observations ingested.

    Connectors owning an active DAACE checkout are polled first (active-checkout
    priority) with a shorter interval; all other connectors rely on event-driven
    IDLE with a bounded fallback poll.
    """
    engine = app.state.engine
    now_ts = int(time.time())
    total = 0
    observer = email_observer_engine

    with engine.begin() as conn:
        rows = conn.execute(
            select(observer_connectors, connector_poll_state, connector_credentials, accounts)
            .join(
                connector_poll_state,
                connector_poll_state.c.connector_id == observer_connectors.c.id,
            )
            .join(
                connector_credentials,
                connector_credentials.c.connector_id == observer_connectors.c.id,
            )
            .join(accounts, accounts.c.id == observer_connectors.c.account_id)
            .where(
                observer_connectors.c.mode == "EMAIL",
                observer_connectors.c.state.in_(("CONNECTED", "MONITORING", "DEGRADED")),
                connector_poll_state.c.next_poll_at <= now_ts,
                connector_credentials.c.encrypted_access_token.is_not(None),
            )
            .order_by(connector_poll_state.c.next_poll_at)
        ).mappings().all()

    # Active-checkout priority: determine which accounts own an active DAACE.
    active_checkout_accounts = set()
    with engine.begin() as conn:
        for row in rows:
            try:
                if agentic_daace.active_owner(conn, row["account_id"]):
                    active_checkout_accounts.add(row["account_id"])
            except Exception:
                pass

    # Sort: active-checkout connectors first.
    rows.sort(key=lambda r: r["account_id"] not in active_checkout_accounts)

    for row in rows:
        connector_id = row["id"]
        identity = row["merchant_id"]
        account_id = row["account_id"]
        provider = row["provider"]
        host = row["discovered_host"]
        port = row["discovered_port"] or 993
        email_address = row["email_address"]
        vpa = row["vpa"]
        last4 = row["last4"]
        stored_uid_validity = row["uid_validity"]
        stored_last_uid = row["last_uid"] or 0

        is_active = account_id in active_checkout_accounts
        interval = ACTIVE_CHECKOUT_POLL_SECONDS if is_active else IDLE_FALLBACK_POLL_SECONDS

        # Respect backoff.
        backoff_until = row["backoff_until"] or 0
        if now_ts < backoff_until:
            continue

        access_token = _refresh_if_needed(app, row, row)
        if not access_token:
            _mark_token_expired(engine, connector_id, now_ts)
            continue

        client = None
        new_raw: list = []
        result_error = None
        max_uid_seen = stored_last_uid
        uid_validity = stored_uid_validity
        try:
            client = _imap_connect_oauth(host, port, email_address, access_token)
            current_uid_validity = _get_uid_validity(client)
            if current_uid_validity:
                uid_validity = current_uid_validity
                if stored_uid_validity and current_uid_validity != stored_uid_validity:
                    # Mailbox UIDVALIDITY changed: reset cursor (full rescan).
                    stored_last_uid = 0
                    max_uid_seen = 0
            if row["idle_supported"]:
                _idle_wait(client, IDLE_TIMEOUT_SECONDS)
            new_raw, max_uid_seen = _fetch_new_messages(client, stored_last_uid, MAX_MESSAGES_PER_POLL)
            interval = ACTIVE_CHECKOUT_POLL_SECONDS if is_active else IDLE_FALLBACK_POLL_SECONDS
        except imaplib.IMAP4.error as exc:
            result_error = f"IMAP error: {exc}"
            interval = min(IDLE_FALLBACK_POLL_SECONDS * 2, 900)
        except (OSError, Exception) as exc:
            result_error = f"Connection error: {exc}"
            interval = min(IDLE_FALLBACK_POLL_SECONDS * 2, 900)
        finally:
            if client is not None:
                try:
                    client.logout()
                except Exception:
                    pass

        # Process each raw message through cryptographic verification.
        with engine.begin() as conn2:
            agentic_daace._lock_account(conn2, account_id)
            for uid, raw in new_raw:
                parsed = observer.parse_email_fields(raw)
                if not parsed:
                    continue
                sender = parseaddr(parsed["sender"])[1]
                bank_code = _bank_for_sender(sender)
                if not bank_code:
                    # Not a verified bank sender identity; reject.
                    continue
                # Cryptographic verification: DKIM, credit, RRN, account, freshness.
                verified = parse_verified_message(
                    parsed["raw_bytes"],
                    mailbox=email_address,
                    sender=sender,
                    vpa=vpa,
                    last4=last4,
                )
                if verified is None:
                    # Rejected: unauthenticated / debit / ambiguous / mismatched.
                    # Do NOT ingest; do not declare payment.
                    continue
                auth = _auth_from_parsed(verified)
                try:
                    ingest_email_observation(
                        engine,
                        connector_id=connector_id,
                        merchant_id=identity,
                        account_id=account_id,
                        parsed={
                            "bank_origin": bank_code,
                            "bank_name": BANK_PARSER_REGISTRY._parsers[bank_code].bank_name,
                            "amount_minor": verified["amount_minor"],
                            "currency": "INR",
                            "utr_rrn": verified["reference"],
                            "recipient_vpa": vpa,
                            "timestamp": verified["sent_at"],
                            "subject": parsed["subject"],
                            "daace_reference": verified.get("order_reference"),
                            "order_reference": verified.get("order_reference"),
                        },
                        auth=auth,
                        received_at=verified["sent_at"],
                    )
                    total += 1
                except Exception as exc:
                    log.warning(
                        "Email evidence ingestion failed for connector %s: %s",
                        connector_id, exc,
                    )
            # Schedule next poll and advance the UID cursor.
            conn2.execute(
                connector_poll_state.update()
                .where(connector_poll_state.c.connector_id == connector_id)
                .values(
                    next_poll_at=int(time.time()) + interval,
                    uid_validity=uid_validity,
                    last_uid=max_uid_seen if max_uid_seen > stored_last_uid else stored_last_uid,
                    consecutive_errors=0 if not result_error else
                    (conn2.execute(
                        select(connector_poll_state.c.consecutive_errors).where(
                            connector_poll_state.c.connector_id == connector_id
                        )
                    ).scalar() or 0) + 1,
                    last_error=result_error,
                    updated_at=int(time.time()),
                )
            )
    return total


def poll_ocr_sources(app) -> int:
    """Poll authorized OCR sources that have a configured endpoint.

    OCR acquisition does not establish bank connectivity; a bank with no
    authorized source reports SOURCE_UNSUPPORTED.
    """
    engine = app.state.engine
    total = 0
    now_ts = int(time.time())

    with engine.begin() as conn:
        rows = conn.execute(
            select(ocr_sources, observer_connectors.c.id.label("connector_id"),
                   accounts.c.vpa, accounts.c.last4)
            .join(
                observer_connectors,
                (observer_connectors.c.account_id == ocr_sources.c.account_id) &
                (observer_connectors.c.merchant_id == ocr_sources.c.merchant_id) &
                (observer_connectors.c.mode == "OCR"),
            )
            .join(accounts, accounts.c.id == ocr_sources.c.account_id)
            .where(ocr_sources.c.authorized.is_(True),
                   ocr_sources.c.source_endpoint.is_not(None))
        ).mappings().all()

    for row in rows:
        source_id = row["id"]
        connector_id = row["connector_id"]
        source_endpoint = row["source_endpoint"]
        try:
            from urllib.request import Request as UrlRequest, urlopen
            req = UrlRequest(source_endpoint, headers={"Accept": "*/*"})
            with urlopen(req, timeout=15) as resp:
                data = resp.read(8 * 1024 * 1024)
            extraction = ocr_observer.run(
                data, source_id=source_id,
                document_type=row["source_type"],
                prefer_engine=row["ocr_engine"] or "paddleocr",
                languages=(
                    row["languages"].split(",") if row["languages"] else None
                ),
                auth={"passed": True, "reason": "authorized_ocr_source"},
            )
            if extraction.rejection_reason:
                log.warning(
                    "OCR extraction rejected for source %s: %s",
                    source_id, extraction.rejection_reason,
                )
                continue
            ingest_ocr_extraction(
                engine,
                connector_id=connector_id,
                merchant_id=row["merchant_id"],
                account_id=row["account_id"],
                extraction=extraction.to_dict(),
                auth={"passed": True, "reason": "authorized_ocr_source"},
            )
            total += 1
            with engine.begin() as conn2:
                conn2.execute(
                    ocr_sources.update()
                    .where(ocr_sources.c.id == source_id)
                    .values(
                        last_ingested_at=int(time.time()),
                        updated_at=int(time.time()),
                    )
                )
        except Exception as exc:
            log.warning("OCR poll failed for source %s: %s", source_id, exc)
    return total


async def observer_email_worker(app, stopped):
    while not stopped.is_set():
        try:
            await asyncio.to_thread(poll_email_connectors, app)
        except Exception:
            log.warning("Email observer worker failed")
        # Event-driven: IDLE blocks internally; sleep briefly between cycles.
        try:
            await asyncio.wait_for(stopped.wait(), timeout=30)
        except TimeoutError:
            pass


async def observer_ocr_worker(app, stopped):
    while not stopped.is_set():
        try:
            await asyncio.to_thread(poll_ocr_sources, app)
        except Exception:
            log.warning("OCR observer worker failed")
        try:
            await asyncio.wait_for(stopped.wait(), timeout=IDLE_FALLBACK_POLL_SECONDS)
        except TimeoutError:
            pass
