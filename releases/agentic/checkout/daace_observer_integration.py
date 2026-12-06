"""DAACE integration for universal observer evidence.

Both email and OCR observers feed one unified financial evidence interface
connected to the DAACE engine. Provides:

- Exact amount correlation
- Receiving account correlation
- RRN/UTR validation
- Checkout reference correlation
- Evidence authenticity verification
- Timestamp validation
- Atomic transaction matching
- Duplicate payment prevention
- Replay protection
- Idempotent payment callbacks
- Durable callback delivery

Evidence that cannot be uniquely matched to a checkout is retained as
unmatched evidence rather than declaring payment successful.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any, Optional

from sqlalchemy import select

from checkout.agentic_api import enqueue_callback, callback_endpoint, digest
from checkout.agentic_storage import (
    accounts,
    callback_outbox,
    connector_evidence,
    daace_bank_evidence,
    daace_instances,
    daace_matches,
    merchants,
    orders,
    amount_reservations,
)
from checkout import agentic_daace

log = logging.getLogger("daace_observer_integration")

OBSERVER_CALLBACK_EVENT = "OBSERVER_CREDIT_OBSERVED"
DAACE_CERTIFIED_EVENT = "DAACE_CERTIFIED"


def _now() -> int:
    return int(time.time())


def _evidence_digest(bank_code: str, amount_paise: int, rrn: Optional[str],
                     upi_id: Optional[str], ts: Optional[int]) -> str:
    parts = "|".join(str(x) for x in [
        bank_code, amount_paise, rrn, upi_id, ts, "daace_observer",
    ])
    return hashlib.sha256(parts.encode()).hexdigest()


def ingest_observer_evidence(
    engine,
    *,
    connector_id: str,
    merchant_id: str,
    account_id: str,
    bank_code: str,
    bank_name: str,
    credit_debit: str,
    amount_paise: int,
    currency: str,
    rrn: Optional[str],
    upi_id: Optional[str],
    account_identifier: Optional[str],
    transaction_timestamp: Optional[int],
    remarks: Optional[str],
    checkout_reference: Optional[str],
    sender_authentication: dict,
    evidence_provenance: str,
    is_real_time_notification: bool,
    confidence: float,
    parser_version: str,
    raw_reference: Optional[str] = None,
) -> dict[str, Any]:
    """Ingest one authenticated observer evidence record into DAACE.

    Idempotent on evidence_digest. Attempts deterministic DAACE matching and,
    on success, certifies and enqueues an idempotent merchant callback.
    Unmatched authentic evidence is retained as unmatched (not declared paid).
    """
    now_ts = _now()
    if amount_paise <= 0 or currency != "INR":
        raise ValueError("Invalid authenticated bank observation")
    if rrn and not agentic_daace.validate_rrn(rrn):
        raise ValueError("Invalid RRN/UTR format")

    evidence_digest = _evidence_digest(
        bank_code, amount_paise, rrn, upi_id, transaction_timestamp
    )

    with engine.begin() as conn:
        # Tenant isolation: lock the receiving account.
        agentic_daace._lock_account(conn, account_id)
        acct = conn.execute(
            select(accounts.c.merchant_id, accounts.c.vpa).where(
                accounts.c.id == account_id,
            )
        ).mappings().first()
        if not acct or acct["merchant_id"] != merchant_id:
            raise ValueError("Receiving account not found for merchant")

        # Idempotency: reject duplicate evidence.
        existing = conn.execute(
            select(connector_evidence).where(
                connector_evidence.c.evidence_digest == evidence_digest,
                connector_evidence.c.account_id == account_id,
            )
        ).mappings().first()
        if existing is not None:
            return {
                "evidence_id": existing["id"],
                "state": "duplicate",
                "matched_daace_id": existing["matched_daace_id"],
                "payment_status": "PENDING",
            }

        # Persist connector evidence (unmatched until DAACE confirms).
        evidence_id = "evobs_" + hashlib.sha256(
            f"{evidence_digest}_{now_ts}".encode()
        ).hexdigest()[:32]
        conn.execute(
            connector_evidence.insert().values(
                id=evidence_id,
                connector_id=connector_id,
                account_id=account_id,
                merchant_id=merchant_id,
                source_type=evidence_provenance,
                amount_paise=amount_paise,
                currency=currency,
                rrn=rrn,
                upi_id=upi_id,
                receiving_account_identifier=account_identifier,
                transaction_timestamp=transaction_timestamp or now_ts,
                credit_debit=credit_debit,
                checkout_reference=checkout_reference,
                sender_authentication=json.dumps(sender_authentication, sort_keys=True),
                evidence_digest=evidence_digest,
                raw_reference=raw_reference,
                matched_daace_id=None,
                consumed=False,
                observer_ingestion_timestamp=now_ts,
                created_at=now_ts,
            )
        )

        # Ingest into DAACE bank evidence (idempotent on event_id=rrn).
        event_id = hashlib.sha256(f"daace_event_{rrn or evidence_digest}".encode()).hexdigest()
        daace_ev = agentic_daace.ingest_bank_evidence(
            conn,
            event_id=event_id,
            account_id=account_id,
            amount_paise=amount_paise,
            currency=currency,
            rrn=rrn,
            bank_credit_timestamp=transaction_timestamp or now_ts,
            observer_ingestion_timestamp=now_ts,
            evidence_digest=evidence_digest,
        )
        if daace_ev["state"] == "duplicate":
            # Already ingested; mark connector evidence consumed and return.
            conn.execute(
                connector_evidence.update()
                .where(connector_evidence.c.id == evidence_id)
                .values(consumed=True, matched_daace_id=daace_ev["matched_daace_id"])
            )
            return {
                "evidence_id": evidence_id,
                "state": "duplicate",
                "matched_daace_id": daace_ev["matched_daace_id"],
                "payment_status": "PENDING",
            }

        daace_evidence_id = daace_ev["evidence_id"]

        # Attempt deterministic DAACE match.
        match = agentic_daace.attempt_deterministic_match(conn, daace_evidence_id)
        matched_daace_id = match["daace_id"] if match else None
        financially_verified = bool(match.get("financially_verified")) if match else False
        payment_status = match.get("payment_status", "PENDING") if match else "PENDING"

        if match:
            # Bind connector evidence to the matched DAACE.
            conn.execute(
                connector_evidence.update()
                .where(connector_evidence.c.id == evidence_id)
                .values(matched_daace_id=matched_daace_id, consumed=True)
            )
            # Certify + enqueue idempotent callback + close DAACE.
            _certify_and_callback(conn, engine, match, daace_evidence_id, now_ts)

        return {
            "evidence_id": evidence_id,
            "daace_evidence_id": daace_evidence_id,
            "state": "matched" if match else "unmatched",
            "matched_daace_id": matched_daace_id,
            "financially_verified": financially_verified,
            "payment_status": payment_status,
            "certified": financially_verified,
        }


def _certify_and_callback(
    conn, engine, match: dict, daace_evidence_id: str, now_ts: int
) -> None:
    """Certify the matched DAACE and enqueue an idempotent merchant callback.

    Durable callback delivery with bounded retries and dead-letter handling.
    """
    daace_id = match["daace_id"]
    instance = agentic_daace.get_daace(conn, daace_id)
    if not instance or instance["terminal"]:
        return
    merchant_id = instance["merchant_id"]
    account_id = instance["account_id"]
    amount_paise = instance["amount_paise"]
    rrn = instance["bank_rrn"]

    # Callback destination: merchant callback_url, else fall back to env.
    callback_url = conn.scalar(
        select(merchants.c.callback_url).where(merchants.c.id == merchant_id)
    )
    if not callback_url:
        # Leave matched credit for retry; do not fabricate a destination.
        log.warning("No callback URL for merchant %s; callback retained", merchant_id)
        return
    try:
        endpoint = callback_endpoint(callback_url)
    except ValueError:
        log.warning("Unapproved callback destination for merchant %s", merchant_id)
        return

    # KMS certification (fail-closed: no certification without KMS).
    try:
        cert = agentic_daace.certify_daace(conn, daace_id=daace_id)
    except agentic_daace.DaaceError as exc:
        log.error("DAACE KMS certification unavailable: %s", exc)
        return

    verification = agentic_daace.get_payment_verification_result(conn, daace_id)
    if not verification["financially_verified"] or verification["payment_status"] != "PAID":
        log.error("Certified callback requires a verified payment")
        return

    # Enqueue idempotent DAACE_CERTIFIED callback.
    callback_id = enqueue_callback(
        conn,
        order_id=None,
        merchant_id=merchant_id,
        callback_url=callback_url,
        event_type=DAACE_CERTIFIED_EVENT,
        payload={
            **cert,
            "domain": "DISHA8.2:DAACE:BANK_CREDIT_OBSERVATION",
            "merchant_id": verification["merchant_id"],
            "account_id": verification["account_id"],
            "amount_minor": cert["amount_paise"],
            "status": verification["payment_status"],
            "rrn": rrn,
        },
        now=now_ts,
        daace_id=daace_id,
    )
    # Mark DAACE certified and close (release VPA when safe).
    agentic_daace.close_daace(conn, daace_id=daace_id, terminal_state="CLOSED")

    # Deliver callback synchronously with bounded retry via the outbox worker.
    row = conn.execute(
        select(callback_outbox).where(callback_outbox.c.id == callback_id)
    ).mappings().first()
    if row:
        try:
            from urllib.request import Request as UrlRequest, urlopen
            import socket, ssl
            from ipaddress import ip_address
            from urllib.parse import urlsplit
            endpoint_obj = callback_endpoint(callback_url)
            host = endpoint_obj.hostname
            addresses = [
                ip_address(info[4][0])
                for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            ]
            if not addresses:
                raise OSError("No address")
            target = endpoint_obj.path or "/"
            if endpoint_obj.query:
                target += "?" + endpoint_obj.query
            context = ssl.create_default_context()
            with socket.create_connection((str(addresses[0]), 443), 5) as peer:
                with context.wrap_socket(peer, server_hostname=host) as sock:
                    from http.client import HTTPSConnection
                    conn_h = HTTPSConnection(host, timeout=5, context=context)
                    conn_h.sock = sock
                    conn_h.request(
                        "POST", target,
                        body=row["payload_json"].encode(),
                        headers={
                            "Content-Type": "application/json",
                            "Idempotency-Key": row["id"],
                            "X-Disha-Event": row["event_type"],
                            "X-Disha-Order": daace_id or "",
                        },
                    )
                    with conn_h.getresponse() as resp:
                        if not 200 <= resp.status < 300:
                            raise OSError("Callback not acknowledged")
            conn.execute(
                callback_outbox.update()
                .where(callback_outbox.c.id == callback_id)
                .values(delivered_at=now_ts)
            )
            log.info("Observer callback delivered: %s", callback_id)
        except Exception as exc:
            log.warning("Observer callback delivery deferred: %s", exc)
            # next_retry_at already set by enqueue_callback; outbox worker retries


def ingest_email_observation(
    engine,
    *,
    connector_id: str,
    merchant_id: str,
    account_id: str,
    parsed: dict,
    auth: dict,
    received_at: int,
) -> dict[str, Any]:
    """Convenience wrapper for email-observer parsed messages."""
    return ingest_observer_evidence(
        engine,
        connector_id=connector_id,
        merchant_id=merchant_id,
        account_id=account_id,
        bank_code=parsed.get("bank_origin", "UNKNOWN"),
        bank_name=parsed.get("bank_origin", "Unknown Bank"),
        credit_debit="CREDIT",
        amount_paise=parsed["amount_minor"],
        currency=parsed.get("currency", "INR"),
        rrn=parsed.get("utr_rrn"),
        upi_id=parsed.get("recipient_vpa"),
        account_identifier=None,
        transaction_timestamp=parsed.get("timestamp", received_at),
        remarks=parsed.get("subject"),
        checkout_reference=parsed.get("daace_reference") or parsed.get("order_reference"),
        sender_authentication=auth,
        evidence_provenance="email",
        is_real_time_notification=True,
        confidence=parsed.get("confidence", 0.85),
        parser_version="1.0.0",
        raw_reference=parsed.get("utr_rrn"),
    )


def ingest_ocr_extraction(
    engine,
    *,
    connector_id: str,
    merchant_id: str,
    account_id: str,
    extraction: dict,
    auth: dict,
) -> dict[str, Any]:
    """Convenience wrapper for OCR observer extractions."""
    return ingest_observer_evidence(
        engine,
        connector_id=connector_id,
        merchant_id=merchant_id,
        account_id=account_id,
        bank_code=extraction.get("bank_code", "UNKNOWN"),
        bank_name=extraction.get("bank_name", "Unknown Bank"),
        credit_debit=extraction.get("credit_debit", "UNKNOWN"),
        amount_paise=extraction["amount_paise"],
        currency=extraction.get("currency", "INR"),
        rrn=extraction.get("rrn"),
        upi_id=extraction.get("upi_id"),
        account_identifier=extraction.get("account_identifier"),
        transaction_timestamp=extraction.get("transaction_timestamp"),
        remarks=extraction.get("remarks"),
        checkout_reference=extraction.get("checkout_reference"),
        sender_authentication=auth,
        evidence_provenance="ocr",
        is_real_time_notification=extraction.get("is_real_time_notification", False),
        confidence=extraction.get("confidence", 0.5),
        parser_version=extraction.get("parser_version", "1.0.0"),
        raw_reference=extraction.get("rrn"),
    )
