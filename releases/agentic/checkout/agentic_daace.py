"""DAACE — DISHA Adaptive Agent Collection Engine.

Core collection engine. One immutable DAACE identity per accepted payment
request. Receiving-resource ownership is PostgreSQL-enforced: at most one
active DAACE owns a receiving account at any time (Formula 5).

All monetary amounts are integer paise. All timestamps are Unix seconds
(UTC, AWS server clock authoritative).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time
from typing import Optional

from sqlalchemy import func, select, update
from sqlalchemy.engine import Connection

from checkout.agentic_storage import (
    DAACE_MAX_COLLECTION_PAISE,
    DAACE_MAX_SUCCESSFUL_PAYMENTS,
    DAACE_OBSERVATION_WINDOW_SECONDS,
    DAACE_ROLLING_WINDOW_SECONDS,
    DAACE_STATES,
    DAACE_TERMINAL_STATES,
    accounts,
    daace_bank_evidence,
    daace_certificates,
    daace_instances,
    daace_matches,
    daace_resource_ownership,
    daace_reservations,
    daace_signals,
)

DAACE_ID_PREFIX = "DISHA-"
DAACE_ID_HEX_BYTES = 6  # 12 hex chars -> collision space large enough for production


def now() -> int:
    return int(time.time())


def generate_public_identity() -> str:
    """Cryptographically secure, globally unique DAACE public identity.

    Example: DISHA-7F28A901C643
    """
    return DAACE_ID_PREFIX + secrets.token_hex(DAACE_ID_HEX_BYTES).upper()


def _validate_state(state: str) -> str:
    if state not in DAACE_STATES:
        raise ValueError(f"Invalid DAACE state: {state}")
    return state


def _lock_account(conn: Connection, account_id: str):
    """Row-lock the receiving account so capacity and ownership checks are atomic."""
    row = conn.execute(
        select(accounts.c.id, accounts.c.merchant_id)
        .where(accounts.c.id == account_id)
        .with_for_update()
    ).mappings().first()
    if row is None:
        raise ValueError("Receiving account not found")
    return row


def _ownership_row(conn: Connection, account_id: str):
    """Fetch or create the exclusive ownership row for an account, locked."""
    row = conn.execute(
        select(daace_resource_ownership)
        .where(daace_resource_ownership.c.account_id == account_id)
        .with_for_update()
    ).mappings().first()
    if row is None:
        conn.execute(
            daace_resource_ownership.insert().values(
                account_id=account_id,
                current_daace_id=None,
                fencing_token=0,
                owned_at=None,
                released_at=None,
                account_id_fk=account_id,
            )
        )
        row = dict(
            account_id=account_id,
            current_daace_id=None,
            fencing_token=0,
            owned_at=None,
            released_at=None,
        )
    return row


def rolling_collection_paise(conn: Connection, account_id: str, window_start: int) -> int:
    """Formula 1: C_v(t) = sum of credited amounts within the rolling window."""
    total = conn.execute(
        select(func.coalesce(func.sum(daace_instances.c.amount_paise), 0)).where(
            daace_instances.c.account_id == account_id,
            daace_instances.c.terminal.is_(True),
            daace_instances.c.amount_matched.is_(True),
            daace_instances.c.bank_credit_timestamp.is_not(None),
            daace_instances.c.bank_credit_timestamp > window_start,
            daace_instances.c.bank_credit_timestamp <= now(),
        )
    ).scalar()
    return int(total or 0)


def outstanding_reservations_paise(conn: Connection, account_id: str) -> int:
    """Formula 2: R_v(t) = sum of outstanding reserved amounts."""
    total = conn.execute(
        select(func.coalesce(func.sum(daace_reservations.c.amount_paise), 0)).where(
            daace_reservations.c.account_id == account_id,
            daace_reservations.c.state == "outstanding",
        )
    ).scalar()
    return int(total or 0)


def available_capacity_paise(conn: Connection, account_id: str) -> int:
    """Formula 3: B_v(t) = max(0, 7000000 - C_v(t) - R_v(t))."""
    now_ts = now()
    collected = rolling_collection_paise(conn, account_id, now_ts - DAACE_ROLLING_WINDOW_SECONDS)
    reserved = outstanding_reservations_paise(conn, account_id)
    return max(0, DAACE_MAX_COLLECTION_PAISE - collected - reserved)


def accepted_count_in_window(conn: Connection, account_id: str, window_start: int) -> int:
    """Count of DAACE instances accepted (created) within the rolling window."""
    count = conn.execute(
        select(func.count()).select_from(daace_instances).where(
            daace_instances.c.account_id == account_id,
            daace_instances.c.created_at > window_start,
            daace_instances.c.created_at <= now(),
        )
    ).scalar()
    return int(count or 0)


def active_owner(conn: Connection, account_id: str):
    """Return the currently exclusively-owning DAACE id, if any."""
    row = conn.execute(
        select(daace_resource_ownership.c.current_daace_id).where(
            daace_resource_ownership.c.account_id == account_id
        )
    ).mappings().first()
    return row["current_daace_id"] if row else None


class DaaceError(Exception):
    pass


class CapacityExceeded(DaaceError):
    pass


class ResourceBusy(DaaceError):
    pass


class NotFound(DaaceError):
    pass


class InvalidTransition(DaaceError):
    pass


def create_daace(
    conn: Connection,
    *,
    merchant_id: str,
    account_id: str,
    amount_paise: int,
    currency: str = "INR",
    test_session_digest: Optional[str] = None,
) -> dict:
    """Formula 4 admission control + Formula 5 exclusive ownership.

    Creates a brand-new DAACE identity, reserves the amount, and acquires
    exclusive temporary ownership of the receiving account's VPA. All within
    a single PostgreSQL transaction (the caller holds the transaction).
    """
    if amount_paise <= 0 or currency != "INR":
        raise DaaceError("Requested amount must be positive and denominated in INR")

    account = _lock_account(conn, account_id)
    if account["merchant_id"] != merchant_id:
        raise NotFound("Receiving account not found for merchant")

    now_ts = now()
    window_start = now_ts - DAACE_ROLLING_WINDOW_SECONDS

    # Capacity: available collection must cover the requested amount.
    available = available_capacity_paise(conn, account_id)
    if amount_paise > available:
        raise CapacityExceeded(
            f"Requested {amount_paise} paise exceeds available capacity {available} paise"
        )

    # Payment slot limit within rolling window.
    accepted = accepted_count_in_window(conn, account_id, window_start)
    outstanding = conn.execute(
        select(func.count()).select_from(daace_reservations).where(
            daace_reservations.c.account_id == account_id,
            daace_reservations.c.state == "outstanding",
        )
    ).scalar()
    if int(accepted or 0) + int(outstanding or 0) >= DAACE_MAX_SUCCESSFUL_PAYMENTS:
        raise CapacityExceeded("Payment slot limit reached for receiving account")

    # Exclusive ownership: no conflicting DAACE may own this receiving account.
    owner_row = _ownership_row(conn, account_id)
    if owner_row["current_daace_id"] is not None:
        raise ResourceBusy("Receiving resource is exclusively owned by an active DAACE")

    # Verify the merchant owns the account (tenant isolation).
    acct = conn.execute(
        select(accounts.c.merchant_id).where(accounts.c.id == account_id)
    ).mappings().first()
    if acct is None or acct["merchant_id"] != merchant_id:
        raise NotFound("Receiving account not found for merchant")

    daace_id = "daace_" + secrets.token_hex(20)
    public_identity = generate_public_identity()
    receiving_vpa = conn.execute(
        select(accounts.c.vpa).where(accounts.c.id == account_id)
    ).scalar()
    if not receiving_vpa:
        raise NotFound("Receiving account has no VPA")

    # Unique public identity guard (collision-safe retry handled by caller if needed).
    existing = conn.execute(
        select(daace_instances.c.id).where(daace_instances.c.public_identity == public_identity)
    ).scalar()
    if existing is not None:
        raise DaaceError("DAACE identity collision; retry")

    fencing_token = int(owner_row["fencing_token"] or 0) + 1

    conn.execute(
        daace_instances.insert().values(
            id=daace_id,
            public_identity=public_identity,
            merchant_id=merchant_id,
            account_id=account_id,
            amount_paise=amount_paise,
            currency=currency,
            state="CREATED",
            receiving_vpa=receiving_vpa,
            test_session_digest=test_session_digest,
            fencing_token=fencing_token,
            created_at=now_ts,
            updated_at=now_ts,
        )
    )
    conn.execute(
        daace_reservations.insert().values(
            id="res_" + secrets.token_hex(22),
            daace_id=daace_id,
            account_id=account_id,
            amount_paise=amount_paise,
            state="outstanding",
            created_at=now_ts,
        )
    )
    # Acquire exclusive ownership (Formula 5 invariant).
    conn.execute(
        daace_resource_ownership.update()
        .where(daace_resource_ownership.c.account_id == account_id)
        .values(
            current_daace_id=daace_id,
            fencing_token=fencing_token,
            owned_at=now_ts,
            released_at=None,
        )
    )
    # Transition CREATED -> RESERVED atomically.
    conn.execute(
        daace_instances.update()
        .where(daace_instances.c.id == daace_id)
        .values(state="RESERVED", updated_at=now_ts)
    )

    return {
        "id": daace_id,
        "public_identity": public_identity,
        "merchant_id": merchant_id,
        "account_id": account_id,
        "amount_paise": amount_paise,
        "currency": currency,
        "state": "RESERVED",
        "receiving_vpa": receiving_vpa,
        "fencing_token": fencing_token,
        "created_at": now_ts,
    }


def get_daace(conn: Connection, daace_id: str) -> Optional[dict]:
    row = conn.execute(
        select(daace_instances).where(daace_instances.c.id == daace_id)
    ).mappings().first()
    return dict(row) if row else None


def record_signal(
    conn: Connection,
    *,
    daace_id: str,
    event: str,
    client_ts: Optional[int] = None,
) -> dict:
    """Idempotent browser journey signal ingestion (Formula: server timestamps authoritative).

    The first checkout_opened or copy_successful starts the observation window.
    Repeated copies do not create another DAACE or restart the timer.
    """
    instance = get_daace(conn, daace_id)
    if instance is None:
        raise NotFound("DAACE not found")
    _lock_account(conn, instance["account_id"])
    instance = get_daace(conn, daace_id)
    now_ts = now()
    if event in {"checkout_opened", "copy_successful"} and (instance["terminal"] or (instance["first_copy_at"] is None and now_ts >= instance["created_at"] + DAACE_OBSERVATION_WINDOW_SECONDS)):
        raise InvalidTransition("Collection session expired")
    signal_id = "sig_" + secrets.token_hex(22)
    conn.execute(
        daace_signals.insert().values(
            id=signal_id,
            daace_id=daace_id,
            event=event,
            client_ts=client_ts,
            server_ts=now_ts,
            created_at=now_ts,
        )
    )

    # Start once, using the existing persisted observation anchor.
    if event in {"checkout_opened", "copy_successful"} and instance["state"] in {"RESERVED", "DISPATCHED", "COPIED"}:
        if instance["first_copy_at"] is None:
            conn.execute(
                daace_instances.update()
                .where(daace_instances.c.id == daace_id)
                .values(
                    state="OBSERVING" if event == "checkout_opened" else "COPIED",
                    first_copy_at=now_ts,
                    observation_window_ends_at=now_ts + DAACE_OBSERVATION_WINDOW_SECONDS,
                    updated_at=now_ts,
                )
            )
            instance = dict(instance, state="OBSERVING" if event == "checkout_opened" else "COPIED",
                            first_copy_at=now_ts,
                            observation_window_ends_at=now_ts + DAACE_OBSERVATION_WINDOW_SECONDS)

            from checkout.agentic_storage import merchant_mailboxes
            conn.execute(merchant_mailboxes.update().where(
                merchant_mailboxes.c.account_id == instance["account_id"],
                merchant_mailboxes.c.merchant_id == instance["merchant_id"],
                merchant_mailboxes.c.refresh_cipher.is_not(None),
            ).values(next_poll_at=0))

    return {"signal_id": signal_id, "daace_id": daace_id, "event": event, "server_ts": now_ts}


def start_observation(conn: Connection, daace_id: str) -> dict:
    """Explicitly move a copied DAACE into the OBSERVING window."""
    instance = get_daace(conn, daace_id)
    if instance is None:
        raise NotFound("DAACE not found")
    if instance["state"] not in {"COPIED", "OBSERVING"}:
        raise InvalidTransition(f"Cannot start observation from state {instance['state']}")
    now_ts = now()
    ends_at = instance["observation_window_ends_at"]
    if ends_at is None:
        ends_at = now_ts + DAACE_OBSERVATION_WINDOW_SECONDS
    conn.execute(
        daace_instances.update()
        .where(daace_instances.c.id == daace_id)
        .values(state="OBSERVING", observation_window_ends_at=ends_at, updated_at=now_ts)
    )
    record_signal(conn, daace_id=daace_id, event="observation_started")
    return {"daace_id": daace_id, "state": "OBSERVING",
            "observation_window_ends_at": ends_at}


def ingest_bank_evidence(
    conn: Connection,
    *,
    event_id: str,
    account_id: str,
    amount_paise: int,
    currency: str,
    rrn: Optional[str],
    bank_credit_timestamp: int,
    observer_ingestion_timestamp: int,
    evidence_digest: Optional[str] = None,
) -> dict:
    """Durable incremental bank-credit ingestion. Idempotent on event_id."""
    now_ts = now()
    if (not re.fullmatch(r"[0-9a-f]{64}", event_id) or not re.fullmatch(r"[0-9a-f]{64}", evidence_digest or "") or
            not re.fullmatch(r"[0-9]{12}", rrn or "") or currency != "INR" or amount_paise <= 0 or
            not 0 < bank_credit_timestamp <= observer_ingestion_timestamp <= now_ts):
        raise DaaceError("Invalid authenticated bank observation")
    _lock_account(conn, account_id)
    existing = conn.execute(
        select(daace_bank_evidence).where((daace_bank_evidence.c.event_id == event_id) | (daace_bank_evidence.c.rrn == rrn))
    ).mappings().first()
    if existing is not None:
        return {
            "event_id": event_id,
            "state": "duplicate",
            "matched_daace_id": existing["matched_daace_id"],
        }

    evidence_id = "ev_" + secrets.token_hex(22)
    conn.execute(
        daace_bank_evidence.insert().values(
            id=evidence_id,
            event_id=event_id,
            account_id=account_id,
            amount_paise=amount_paise,
            currency=currency,
            rrn=rrn,
            bank_credit_timestamp=bank_credit_timestamp,
            observer_ingestion_timestamp=observer_ingestion_timestamp,
            evidence_digest=evidence_digest,
            matched_daace_id=None,
            consumed=False,
            created_at=now_ts,
        )
    )
    return {
        "evidence_id": evidence_id,
        "event_id": event_id,
        "state": "received",
        "matched_daace_id": None,
    }


def _rr_n_unused(conn: Connection, rrn: Optional[str]) -> bool:
    if rrn is None:
        return True
    used = conn.execute(
        select(func.count()).select_from(daace_bank_evidence).where(
            daace_bank_evidence.c.rrn == rrn,
            daace_bank_evidence.c.consumed.is_(True),
        )
    ).scalar()
    return int(used or 0) == 0


def validate_rrn(rrn: Optional[str]) -> bool:
    """Validate a bank RRN / UTR reference.

    A qualified RRN is exactly 12 digits. A correctly formatted RRN alone does
    not establish financial authenticity — it must be bound to authenticated
    bank-originated evidence and uniquely correlated to a merchant collection.
    """
    if rrn is None:
        return False
    return bool(re.fullmatch(r"[0-9]{12}", rrn))


def reconcile_late_evidence(conn: Connection, evidence_id: str) -> Optional[dict]:
    """Reconcile authenticated bank evidence that arrived after the observation
    window elapsed (H08).

    Late evidence that is authentic (valid digest, 12-digit RRN, exact amount)
    but outside any DAACE's observation window is preserved for reconciliation
    rather than silently discarded. It is bound to the DAACE that exclusively
    owned the receiving account at the credit timestamp, transitioning that
    DAACE to RECONCILIATION_REQUIRED. Ambiguous late credits (multiple eligible
    DAACEs on the same account+amount) are not arbitrarily assigned.
    """
    evidence = conn.execute(
        select(daace_bank_evidence).where(daace_bank_evidence.c.id == evidence_id)
    ).mappings().first()
    if evidence is None:
        raise NotFound("Bank evidence not found")
    if evidence["consumed"] or evidence["matched_daace_id"] is not None:
        return None  # already processed
    if not validate_rrn(evidence["rrn"]) or not evidence["evidence_digest"]:
        return None  # not authentic; leave unmatched
    if evidence["currency"] != "INR" or not evidence["amount_paise"] or evidence["amount_paise"] <= 0:
        return None

    account_id = evidence["account_id"]
    amount_paise = evidence["amount_paise"]
    bank_ts = evidence["bank_credit_timestamp"]

    # Find DAACEs that exclusively owned this account (current or historical
    # owners on this account+amount), not limited by observation window.
    candidates = conn.execute(
        select(daace_instances).where(
            daace_instances.c.account_id == account_id,
            daace_instances.c.amount_paise == amount_paise,
            daace_instances.c.terminal.is_(False),
        )
    ).mappings().all()

    # Only consider DAACEs that held exclusive ownership at some point.
    eligible = [
        d for d in candidates
        if d["bank_rrn"] is None and d["state"] in ("RESERVED", "OBSERVING", "COPIED", "DISPATCHED", "TIMEOUT")
    ]

    if len(eligible) != 1:
        # Ambiguous: do not arbitrarily assign a late credit to a collection.
        return None

    daace = eligible[0]
    # Historical credit cannot belong to a collection created after the credit.
    # Preserve it as unassigned evidence, without blocking a new checkout.
    if bank_ts < daace["created_at"]:
        return None
    daace_id = daace["id"]

    # Bind the evidence to this DAACE and mark it for reconciliation.
    conn.execute(
        daace_bank_evidence.update()
        .where(daace_bank_evidence.c.id == evidence_id)
        .values(matched_daace_id=daace_id, consumed=True)
    )
    conn.execute(
        daace_instances.update()
        .where(daace_instances.c.id == daace_id)
        .values(
            state="RECONCILIATION_REQUIRED",
            bank_credit_timestamp=evidence["bank_credit_timestamp"],
            bank_rrn=evidence["rrn"],
            amount_matched=True,
            rrn_consumed=True,
            updated_at=now(),
        )
    )
    record_signal(conn, daace_id=daace_id, event="late_evidence_reconciled")
    return {
        "evidence_id": evidence_id,
        "daace_id": daace_id,
        "state": "RECONCILIATION_REQUIRED",
        "rrn": evidence["rrn"],
        "amount_paise": amount_paise,
    }


def attempt_deterministic_match(conn: Connection, evidence_id: str) -> Optional[dict]:
    """Formula 8-11 deterministic matching.

    E(D,C) = AccountMatch x AmountMatch x TimeEligibility x RRNUnused x
    OwnershipValidity x EvidenceAuthenticity. All components Boolean.
    """
    evidence = conn.execute(
        select(daace_bank_evidence).where(daace_bank_evidence.c.id == evidence_id)
    ).mappings().first()
    if evidence is None:
        raise NotFound("Bank evidence not found")
    if evidence["consumed"]:
        return None  # already consumed; do not double-consume
    if evidence["matched_daace_id"] is not None:
        return None  # already matched
    _lock_account(conn, evidence["account_id"])
    evidence = conn.execute(select(daace_bank_evidence).where(daace_bank_evidence.c.id == evidence_id).with_for_update()).mappings().first()
    if not evidence or evidence["consumed"] or evidence["matched_daace_id"]:
        return None
    if evidence["currency"] != "INR" or not evidence["rrn"] or not re.fullmatch(r"[0-9]{12}", evidence["rrn"]):
        return None
    if evidence["bank_credit_timestamp"] > now() or evidence["observer_ingestion_timestamp"] < evidence["bank_credit_timestamp"]:
        return None

    account_id = evidence["account_id"]
    amount_paise = evidence["amount_paise"]
    rrn = evidence["rrn"]
    from checkout.agentic_replay import lock_reference
    from checkout.agentic_storage import evidence_consumption
    digest = lock_reference(conn, rrn)
    if conn.scalar(select(evidence_consumption.c.order_id).where(
        evidence_consumption.c.reference_namespace == "UPI",
        evidence_consumption.c.reference_digest == digest,
    )) is not None:
        return None
    bank_ts = evidence["bank_credit_timestamp"]

    # Find DAACE instances that held exclusive ownership of this account and
    # are in an observably-matchable state.
    candidates = conn.execute(
        select(daace_instances).where(
            daace_instances.c.account_id == account_id,
            daace_instances.c.state.in_(("OBSERVING", "COPIED", "DISPATCHED")),
        )
    ).mappings().all()

    evidence_authentic = bool(evidence["evidence_digest"])
    for daace in candidates:
        account_match = daace["account_id"] == account_id
        amount_match = daace["amount_paise"] == amount_paise
        # Time eligibility: credit within observation window of the DAACE.
        window_ends = daace["observation_window_ends_at"]
        time_eligible = bool(
            window_ends is not None
            and daace["first_copy_at"] is not None
            and daace["first_copy_at"] <= bank_ts <= window_ends
        )
        rrn_unused = _rr_n_unused(conn, rrn)
        # Ownership validity: this DAACE is the current exclusive owner.
        owner = active_owner(conn, account_id)
        ownership_valid = owner == daace["id"]
        evidence_authentic = bool(evidence["evidence_digest"])

        if all([account_match, amount_match, time_eligible, rrn_unused,
                ownership_valid, evidence_authentic]):
            return _commit_match(conn, daace, evidence, match_type="deterministic", score=1.0)

    # No timely match found. If the evidence is authentic but arrived after all
    # observation windows, preserve it for reconciliation (H08) rather than
    # silently discarding genuine late bank credit.
    if evidence_authentic and validate_rrn(rrn):
        return reconcile_late_evidence(conn, evidence_id)

    return None


def _commit_match(
    conn: Connection,
    daace: dict,
    evidence: dict,
    *,
    match_type: str,
    score: Optional[float],
) -> dict:
    """Atomically bind RRN to DAACE identity, mark consumed, transition states."""
    now_ts = now()
    daace_id = daace["id"]
    evidence_id = evidence["id"]

    # Mark evidence consumed and bound to this DAACE.
    conn.execute(
        daace_bank_evidence.update()
        .where(daace_bank_evidence.c.id == evidence_id)
        .values(matched_daace_id=daace_id, consumed=True)
    )
    # Insert match record.
    match_id = "match_" + secrets.token_hex(20)
    conn.execute(
        daace_matches.insert().values(
            id=match_id,
            daace_id=daace_id,
            bank_evidence_id=evidence_id,
            match_type=match_type,
            score=score,
            amount_match=True,
            account_match=True,
            time_eligible=True,
            rrn_unused=True,
            ownership_valid=True,
            evidence_authentic=True,
            created_at=now_ts,
        )
    )
    # Transition DAACE OBSERVING -> CREDIT_MATCHED and establish the single
    # authoritative financial-verification result. One qualified observer is
    # sufficient; additional observers are not mandatory.
    conn.execute(
        daace_instances.update()
        .where(daace_instances.c.id == daace_id)
        .values(
            state="CREDIT_MATCHED",
            bank_credit_timestamp=evidence["bank_credit_timestamp"],
            bank_rrn=evidence["rrn"],
            amount_matched=True,
            rrn_consumed=bool(evidence["rrn"] is not None),
            financially_verified=True,
            payment_status="PAID",
            credit_confirmed=True,
            updated_at=now_ts,
        )
    )
    record_signal(conn, daace_id=daace_id, event="observation_completed")
    return {
        "match_id": match_id,
        "daace_id": daace_id,
        "evidence_id": evidence_id,
        "match_type": match_type,
        "bank_credit_timestamp": evidence["bank_credit_timestamp"],
        "rrn": evidence["rrn"],
        "amount_paise": daace["amount_paise"],
        "financially_verified": True,
        "payment_status": "PAID",
        "credit_confirmed": True,
    }


KMS_ALGORITHM = "RSASSA_PSS_SHA_256"


def kms_sign_digest(digest_bytes: bytes) -> tuple[str, str]:
    """Use the task's AWS identity, sign and verify the same SHA-256 digest."""
    key = os.environ.get("AGENTIC_KMS_KEY_ID", "").strip()
    if not key:
        raise DaaceError("KMS signing key is not configured; observation is not a certificate")
    if len(digest_bytes) != 32:
        raise DaaceError("Invalid certificate digest")
    try:
        import boto3
        from botocore.config import Config
        kms = boto3.client("kms", region_name=os.environ.get("AWS_REGION", "ap-southeast-2"),
                           config=Config(connect_timeout=3, read_timeout=5, retries={"max_attempts": 2}))
        args = dict(KeyId=key, Message=digest_bytes, MessageType="DIGEST", SigningAlgorithm=KMS_ALGORITHM)
        signed = kms.sign(**args)
        verified = kms.verify(**{**args, "KeyId": signed["KeyId"], "Signature": signed["Signature"]})
        if not verified.get("SignatureValid") or verified["KeyId"] != signed["KeyId"] or signed["SigningAlgorithm"] != KMS_ALGORITHM or verified["SigningAlgorithm"] != KMS_ALGORITHM:
            raise ValueError("KMS signature verification failed")
        return signed["Signature"].hex(), signed["KeyId"]
    except Exception:
        raise DaaceError("KMS signing or signature verification failed") from None


def kms_self_test() -> None:
    """A domain-separated non-payment probe, never persisted as a certificate."""
    kms_sign_digest(hashlib.sha256(b"DISHA8.2:DAACE:KMS:SELF-TEST:v1").digest())


def certify_daace(
    conn: Connection,
    *,
    daace_id: str,
    signature: Optional[str] = None,
    key_id: Optional[str] = None,
    schema_version: str = "1.1",
) -> dict:
    """Generate a signed collection certificate and close the DAACE.

    Only callable after a successful deterministic match (CREDIT_MATCHED).
    Atomically commits match + certificate state.
    """
    instance = get_daace(conn, daace_id)
    if instance is None:
        raise NotFound("DAACE not found")
    _lock_account(conn, instance["account_id"])
    instance = get_daace(conn, daace_id)
    if instance["state"] != "CREDIT_MATCHED" or instance["terminal"] or active_owner(conn, instance["account_id"]) != daace_id:
        raise InvalidTransition(f"Cannot certify DAACE in state {instance['state']}")
    if instance["bank_rrn"] is None:
        raise DaaceError("No RRN bound to DAACE; cannot certify")

    now_ts = now()
    certificate_id = "cert_" + secrets.token_hex(20)
    duration = None
    if instance["first_copy_at"] is not None and instance["bank_credit_timestamp"] is not None:
        duration = instance["bank_credit_timestamp"] - instance["first_copy_at"]

    evidence = conn.execute(select(daace_bank_evidence).where(
        daace_bank_evidence.c.matched_daace_id == daace_id,
        daace_bank_evidence.c.consumed.is_(True),
        daace_bank_evidence.c.rrn == instance["bank_rrn"],
    )).mappings().one_or_none()
    if not evidence or not instance["amount_matched"] or not instance["rrn_consumed"]:
        raise DaaceError("Authenticated matched bank evidence missing")
    evidence_digest = evidence["evidence_digest"]
    canonical = {
        "domain": "DISHA8.2:DAACE:BANK_CREDIT_OBSERVATION",
        "schema_version": schema_version, "certificate_id": certificate_id,
        "daace_id": daace_id, "merchant_id": instance["merchant_id"],
        "account_id": instance["account_id"], "amount_paise": instance["amount_paise"],
        "currency": instance["currency"], "rrn": instance["bank_rrn"],
        "bank_credit_timestamp": instance["bank_credit_timestamp"],
        "collection_duration_seconds": duration, "certified_at": now_ts,
        "evidence_digest": evidence_digest, "financially_verified": True,
    }
    canonical_payload = hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    # Ignore all caller-supplied signatures and key identifiers.
    signature, key_id = kms_sign_digest(bytes.fromhex(canonical_payload))

    conn.execute(
        daace_certificates.insert().values(
            id="certrow_" + secrets.token_hex(20),
            daace_id=daace_id,
            certificate_id=certificate_id,
            schema_version=schema_version,
            amount_paise=instance["amount_paise"],
            currency=instance["currency"],
            rrn=instance["bank_rrn"],
            bank_credit_timestamp=instance["bank_credit_timestamp"],
            collection_duration_seconds=duration,
            evidence_digest=evidence_digest,
            signature=signature,
            key_id=key_id,
            certified_at=now_ts,
            canonical_payload=canonical_payload,
        )
    )
    # CREDIT_MATCHED -> CERTIFIED -> CLOSED (lifecycle closure).
    conn.execute(
        daace_instances.update()
        .where(daace_instances.c.id == daace_id)
        .values(state="CERTIFIED", certificate_id=certificate_id, updated_at=now_ts)
    )
    record_signal(conn, daace_id=daace_id, event="observation_completed")

    return {
        "certificate_id": certificate_id,
        "daace_id": daace_id,
        "amount_paise": instance["amount_paise"],
        "currency": instance["currency"],
        "rrn": instance["bank_rrn"],
        "bank_credit_timestamp": instance["bank_credit_timestamp"],
        "collection_duration_seconds": duration,
        "certified_at": now_ts,
        "signature": signature,
        "key_id": key_id,
        "canonical_payload": canonical_payload,
        "evidence_digest": evidence_digest,
        "signature_algorithm": KMS_ALGORITHM,
        "schema_version": schema_version,
        "financially_verified": True,
    }


def get_payment_verification_result(conn: Connection, daace_id: str) -> Optional[dict]:
    """Return the single authoritative financial-verification result for a DAACE.

    Derived only from successfully validated, authenticated bank evidence.
    Certificates, API responses and callbacks must consume this result and must
    not independently declare a verified credit false.
    """
    instance = get_daace(conn, daace_id)
    if instance is None:
        raise NotFound("DAACE not found")
    return {
        "daace_id": daace_id,
        "merchant_id": instance["merchant_id"],
        "account_id": instance["account_id"],
        "amount_paise": instance["amount_paise"],
        "currency": instance["currency"],
        "state": instance["state"],
        "bank_rrn": instance["bank_rrn"],
        "bank_credit_timestamp": instance["bank_credit_timestamp"],
        "amount_matched": bool(instance["amount_matched"]),
        "rrn_consumed": bool(instance["rrn_consumed"]),
        "financially_verified": bool(instance["financially_verified"]),
        "payment_status": instance["payment_status"],
        "credit_confirmed": bool(instance["credit_confirmed"]),
        "certificate_id": instance["certificate_id"],
        "terminal": bool(instance["terminal"]),
        "closed_at": instance["closed_at"],
    }


def close_daace(
    conn: Connection,
    *,
    daace_id: str,
    terminal_state: str = "CLOSED",
    release_vpa: bool = True,
) -> dict:
    """Terminal closure. Closed DAACE identities are immutable and never reused.

    Separates lifecycle closure from resource release: the VPA is released only
    when safe (no unresolved ambiguity that could be a late credit for this DAACE).
    """
    _validate_state(terminal_state)
    if terminal_state not in DAACE_TERMINAL_STATES:
        raise DaaceError(f"{terminal_state} is not a terminal state")

    instance = get_daace(conn, daace_id)
    if instance is None:
        raise NotFound("DAACE not found")
    _lock_account(conn, instance["account_id"])
    instance = get_daace(conn, daace_id)
    if instance["terminal"]:
        return {"daace_id": daace_id, "state": instance["state"], "already_closed": True}

    now_ts = now()
    conn.execute(
        daace_instances.update()
        .where(daace_instances.c.id == daace_id)
        .values(state=terminal_state, terminal=True, closed_at=now_ts, updated_at=now_ts)
    )
    record_signal(conn, daace_id=daace_id, event="observation_completed")

    account_id = instance["account_id"]
    released = False
    if release_vpa:
        # Release ownership only if this DAACE is still the recorded owner.
        owner = active_owner(conn, account_id)
        if owner == daace_id:
            conn.execute(
                daace_resource_ownership.update()
                .where(daace_resource_ownership.c.account_id == account_id)
                .values(current_daace_id=None, released_at=now_ts)
            )
            # Mark reservation consumed/released.
            conn.execute(
                daace_reservations.update()
                .where(daace_reservations.c.daace_id == daace_id)
                .values(state="released", released_at=now_ts)
            )
            released = True

    return {
        "daace_id": daace_id,
        "state": terminal_state,
        "closed_at": now_ts,
        "vpa_released": released,
    }


def expire_timeouts(conn: Connection, *, now_ts: Optional[int] = None) -> list[dict]:
    """Close OBSERVING DAACE instances whose observation window has elapsed (TIMEOUT -> CLOSED)."""
    if now_ts is None:
        now_ts = now()
    due = conn.execute(
        select(daace_instances).where(
            ((daace_instances.c.state.in_(("COPIED", "OBSERVING"))) &
             (daace_instances.c.observation_window_ends_at <= now_ts)) |
            ((daace_instances.c.state == "RESERVED") &
             (daace_instances.c.created_at + DAACE_OBSERVATION_WINDOW_SECONDS <= now_ts))
        )
    ).mappings().all()
    results = []
    for daace in due:
        _lock_account(conn, daace["account_id"])
        current = get_daace(conn, daace["id"])
        if current["terminal"]:
            continue
        if current["state"] == "RESERVED" and current["created_at"] + DAACE_OBSERVATION_WINDOW_SECONDS <= now_ts or current["state"] in {"COPIED", "OBSERVING"} and current["observation_window_ends_at"] is not None and current["observation_window_ends_at"] <= now_ts:
            results.append(close_daace(conn, daace_id=daace["id"], terminal_state="TIMEOUT"))
    return results


def get_capacity(conn: Connection, account_id: str) -> dict:
    """Formula 3 current available capacity for an account."""
    now_ts = now()
    window_start = now_ts - DAACE_ROLLING_WINDOW_SECONDS
    collected = rolling_collection_paise(conn, account_id, window_start)
    reserved = outstanding_reservations_paise(conn, account_id)
    accepted = accepted_count_in_window(conn, account_id, window_start)
    outstanding_count = conn.execute(
        select(func.count()).select_from(daace_reservations).where(
            daace_reservations.c.account_id == account_id,
            daace_reservations.c.state == "outstanding",
        )
    ).scalar()
    available = max(0, DAACE_MAX_COLLECTION_PAISE - collected - reserved)
    return {
        "account_id": account_id,
        "rolling_window_seconds": DAACE_ROLLING_WINDOW_SECONDS,
        "collected_paise": collected,
        "reserved_paise": reserved,
        "available_capacity_paise": available,
        "max_collection_paise": DAACE_MAX_COLLECTION_PAISE,
        "accepted_count": int(accepted or 0),
        "outstanding_reservations": int(outstanding_count or 0),
        "max_successful_payments": DAACE_MAX_SUCCESSFUL_PAYMENTS,
        "can_accept": available > 0 and (int(accepted or 0) + int(outstanding_count or 0)) < DAACE_MAX_SUCCESSFUL_PAYMENTS,
        "exclusive_owner": active_owner(conn, account_id),
        "checked_at": now_ts,
    }
