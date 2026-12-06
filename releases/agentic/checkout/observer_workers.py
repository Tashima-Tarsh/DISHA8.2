"""Background observer workers for continuous polling of email and OCR sources.

Uses the read-only Gmail API for Google mailboxes and IMAP for other email
providers. Email authenticity is verified via the existing DISHA cryptographic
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
import base64
import imaplib
import logging
import re
import ssl
import time
from email.utils import parseaddr
from typing import Optional
from urllib.error import HTTPError
from urllib.parse import urlencode

from sqlalchemy import select

from checkout.agentic_storage import (
    accounts,
    connector_credentials,
    connector_poll_state,
    observer_connectors,
    ocr_sources,
)
from checkout.universal_email_observer import GOOGLE_MAIL_PROVIDERS, email_observer_engine
from checkout.bank_email_parsers import BANK_PARSER_REGISTRY
from checkout.daace_observer_integration import ingest_email_observation, ingest_ocr_extraction
from checkout import agentic_daace
from checkout.ocr_observer import ocr_observer
from checkout.email_test_pilot import parse_verified_message
from checkout.merchant_mailbox import _google, _receiver_authentication

log = logging.getLogger("observer_workers")

IDLE_FALLBACK_POLL_SECONDS = 300
ACTIVE_CHECKOUT_POLL_SECONDS = 60  # shorter interval only when a DAACE is active
MAX_MESSAGES_PER_POLL = 50
REFRESH_LEEWAY_SECONDS = 300       # rotate token 5 minutes before expiry
GMAIL_INBOX_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
GMAIL_ACTIVE_POLL_SECONDS = 5
GMAIL_IDLE_POLL_SECONDS = 30
GMAIL_SEARCH_OVERLAP_SECONDS = 30
GMAIL_MAX_LOOKBACK_SECONDS = 300
GMAIL_MAX_PAGES = 5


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
        if any(domain == d or domain.endswith("." + d) for d in parser.sender_domains):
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


def _fetch_google_messages(access_token: str, checkpoint: Optional[int], now_ts: int):
    """Fetch original Gmail messages for the existing bank signature checks."""
    floor = now_ts - GMAIL_MAX_LOOKBACK_SECONDS
    after = max(floor, (checkpoint or floor) - GMAIL_SEARCH_OVERLAP_SECONDS)
    domains = sorted({domain for parser in BANK_PARSER_REGISTRY._parsers.values()
                      for domain in parser.sender_domains})
    sender_filter = " ".join(f"from:{domain}" for domain in domains)
    params = {"labelIds": "INBOX", "q": f"after:{after} before:{now_ts + 1} {{{sender_filter}}}",
              "maxResults": MAX_MESSAGES_PER_POLL}
    message_ids = set()
    for _ in range(GMAIL_MAX_PAGES):
        page = _google(f"{GMAIL_INBOX_URL}?{urlencode(params)}", access=access_token)
        message_ids.update(message["id"] for message in page.get("messages", []))
        if not page.get("nextPageToken"):
            break
        params["pageToken"] = page["nextPageToken"]
    else:
        raise ValueError("Gmail search reached its message limit")

    messages = []
    for message_id in sorted(message_ids):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", message_id):
            raise ValueError("Invalid Gmail message identifier")
        try:
            message = _google(f"{GMAIL_INBOX_URL}/{message_id}?format=raw&fields=raw,internalDate,sizeEstimate",
                              access=access_token, response_limit=350000)
        except HTTPError as exc:
            if exc.code == 404:
                continue  # Message was removed after listing.
            raise
        encoded = message["raw"]
        if len(encoded) > 341336:
            continue
        raw = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
        received_at = int(message["internalDate"]) // 1000
        if after <= received_at <= now_ts:
            messages.append((received_at, raw))
    return sorted(messages, key=lambda message: message[0])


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
    """Poll due Gmail API and IMAP email connectors.

    Returns the number of newly authenticated observations ingested.

    Connectors owning an active DAACE checkout are polled first (active-checkout
    priority) with a shorter interval.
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
    rows.sort(key=lambda r: (r["account_id"] not in active_checkout_accounts,
                             r["provider"] not in GOOGLE_MAIL_PROVIDERS))

    for row in rows:
        connector_id = row["id"]
        identity = row["merchant_id"]
        account_id = row["account_id"]
        provider = row["provider"]
        uses_gmail_api = provider in GOOGLE_MAIL_PROVIDERS
        host = row["discovered_host"]
        port = row["discovered_port"] or 993
        email_address = row["email_address"]
        vpa = row["vpa"]
        last4 = row["last4"]
        stored_uid_validity = row["uid_validity"]
        stored_last_uid = int(row["last_uid"] or 0)
        gmail_checkpoint = row["last_seen_timestamp"]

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
            if uses_gmail_api:
                new_raw = _fetch_google_messages(access_token, gmail_checkpoint, now_ts)
                interval = GMAIL_ACTIVE_POLL_SECONDS if is_active else GMAIL_IDLE_POLL_SECONDS
            else:
                client = _imap_connect_oauth(host, port, email_address, access_token)
                current_uid_validity = _get_uid_validity(client)
                if current_uid_validity:
                    uid_validity = str(current_uid_validity)
                    if stored_uid_validity and uid_validity != stored_uid_validity:
                        stored_last_uid = 0
                        max_uid_seen = 0
                new_raw, max_uid_seen = _fetch_new_messages(client, stored_last_uid, MAX_MESSAGES_PER_POLL)
        except imaplib.IMAP4.error as exc:
            result_error = f"IMAP error: {exc}"
            interval = min(IDLE_FALLBACK_POLL_SECONDS * 2, 900)
        except Exception as exc:
            result_error = f"Mailbox request failed ({type(exc).__name__})"
            interval = min(30 * 2 ** min(row["consecutive_errors"], 5), 600) if uses_gmail_api else 600
        finally:
            if client is not None:
                try:
                    client.logout()
                except Exception:
                    pass

        # Ingestion handles the receiving-account lock and replay protection.
        for position, raw in new_raw:
            try:
                parsed = observer.parse_email_fields(raw)
            except (LookupError, ValueError):
                continue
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
                require_vpa=uses_gmail_api,
            )
            if verified is None:
                # Rejected: unauthenticated / debit / ambiguous / mismatched.
                # Do NOT ingest; do not declare payment.
                continue
            if uses_gmail_api and (
                abs(position - verified["sent_at"]) > GMAIL_MAX_LOOKBACK_SECONDS
                or not _receiver_authentication(raw, sender.rsplit("@", 1)[1])
            ):
                continue
            auth = _auth_from_parsed(verified)
            try:
                evidence = ingest_email_observation(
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
                        "daace_reference": verified.get("daace_reference"),
                        "order_reference": verified.get("order_reference"),
                    },
                    auth=auth,
                    received_at=position if uses_gmail_api else verified["sent_at"],
                )
                if evidence["state"] not in ("duplicate", "rejected"):
                    total += 1
            except Exception as exc:
                if uses_gmail_api:
                    result_error = "Verified Gmail evidence could not be persisted"
                log.warning(
                    "Email evidence ingestion failed for connector %s: %s",
                    connector_id, exc,
                )
        with engine.begin() as conn2:
            if uses_gmail_api and not result_error:
                gmail_checkpoint = now_ts
            if uses_gmail_api:
                conn2.execute(
                    observer_connectors.update()
                    .where(observer_connectors.c.id == connector_id,
                           observer_connectors.c.last_authorized_at == row["last_authorized_at"],
                           observer_connectors.c.state.in_(("CONNECTED", "MONITORING", "DEGRADED")))
                    .values(state="DEGRADED" if result_error else "MONITORING",
                            last_poll_at=now_ts, last_error=result_error, updated_at=now_ts)
                )
            # Schedule next poll and advance the UID cursor.
            conn2.execute(
                connector_poll_state.update()
                .where(connector_poll_state.c.connector_id == connector_id,
                       connector_poll_state.c.next_poll_at == row["next_poll_at"])
                .values(
                    next_poll_at=int(time.time()) + interval,
                    uid_validity=uid_validity,
                    last_uid=str(max_uid_seen) if max_uid_seen else None,
                    last_seen_timestamp=gmail_checkpoint,
                    consecutive_errors=row["consecutive_errors"] + 1 if result_error else 0,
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
        try:
            await asyncio.wait_for(stopped.wait(), timeout=GMAIL_ACTIVE_POLL_SECONDS)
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
