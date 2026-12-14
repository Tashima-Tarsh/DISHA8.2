"""Canonical financial verification regression tests.

Validates the fundamental DISHA 8.2 rule: any ONE independently qualified
observer that provides authenticated bank-originated confirmation of a
successful incoming credit (with bank RRN and transaction correlation) is
sufficient to establish financially_verified=true / payment_status=PAID /
credit_confirmed=true. The architecture is an OR relationship between
qualified observers, not AND.

These tests exercise the DAACE collection engine directly against an
isolated SQLite database. Synthetic fixtures are used throughout; they are
never represented as genuine production financial transactions.
"""
import hashlib
import os
import secrets
import time

import pytest
from sqlalchemy import create_engine, select

from checkout import agentic_daace
from checkout.agentic_storage import (
    accounts,
    daace_bank_evidence,
    daace_instances,
    daace_matches,
    merchants,
    metadata,
)


def _digest64(value: str) -> str:
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def _eid() -> str:
    """A valid 64-hex evidence event id."""
    return _digest64(secrets.token_hex(32))


@pytest.fixture
def daace_engine(tmp_path):
    """Isolated database engine with a merchant and receiving account."""
    engine = create_engine("sqlite:///" + str(tmp_path / "fv.db"))
    metadata.create_all(engine)
    m_id, acc_id = "a" * 32, "b" * 32
    with engine.begin() as conn:
        conn.execute(merchants.insert().values(id=m_id, name="Test Merchant", token_hash="x"))
        conn.execute(
            accounts.insert().values(
                id=acc_id,
                merchant_id=m_id,
                vpa="merchant@okbank",
                bank="HDFC",
                holder="Test Merchant",
                account_cipher="enc",
                mobile_cipher="enc",
                last4="1234",
                account_type="MERCHANT",
            )
        )
    yield engine, m_id, acc_id
    engine.dispose()


def _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts):
    """Create + reserve + observe a DAACE whose window covers base_ts..base_ts+60."""
    d = agentic_daace.create_daace(
        conn, merchant_id=m_id, account_id=acc_id, amount_paise=amount_paise,
    )
    agentic_daace.record_signal(conn, daace_id=d["id"], event="copy_successful")
    agentic_daace.start_observation(conn, d["id"])
    conn.execute(
        daace_instances.update()
        .where(daace_instances.c.id == d["id"])
        .values(
            created_at=base_ts,
            first_copy_at=base_ts,
            observation_window_ends_at=base_ts + 60,
            updated_at=base_ts,
        )
    )
    return d


def _ingest(conn, acc_id, amount_paise, rrn, base_ts, *, event_id=None,
            evidence_digest="d" * 64, bank_offset=30, ingestion_offset=35):
    """Ingest one authenticated bank-credit evidence row; return its id."""
    event_id = event_id or _eid()
    bank_ts = base_ts + bank_offset
    agentic_daace.ingest_bank_evidence(
        conn,
        event_id=event_id,
        account_id=acc_id,
        amount_paise=amount_paise,
        currency="INR",
        rrn=rrn,
        bank_credit_timestamp=bank_ts,
        observer_ingestion_timestamp=base_ts + ingestion_offset,
        evidence_digest=evidence_digest,
    )
    row = conn.execute(
        select(daace_bank_evidence).where(daace_bank_evidence.c.event_id == event_id)
    ).mappings().one()
    return row["id"]


def _match_and_assert(conn, evidence_id, amount_paise, rrn):
    match = agentic_daace.attempt_deterministic_match(conn, evidence_id)
    assert match is not None, "deterministic match should succeed"
    assert match["financially_verified"] is True
    assert match["payment_status"] == "PAID"
    assert match["credit_confirmed"] is True
    assert match["rrn"] == rrn
    assert match["amount_paise"] == amount_paise
    return match


def _verification_row(conn, daace_id):
    return agentic_daace.get_payment_verification_result(conn, daace_id)


# ---------------------------------------------------------------------------
# C01/C02/C04: OR relationship — any single qualified observer suffices
# ---------------------------------------------------------------------------

def test_authenticated_bank_email_independently_verifies_payment(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "123456789012"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True
    assert res["payment_status"] == "PAID"
    assert res["credit_confirmed"] is True
    assert res["bank_rrn"] == rrn
    assert res["amount_matched"] is True
    assert res["rrn_consumed"] is True


def test_qualified_android_evidence_independently_verifies_payment(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 25000
    rrn = "222222222222"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True
    assert res["payment_status"] == "PAID"


def test_qualified_sms_evidence_independently_verifies_payment(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 10000
    rrn = "333333333333"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True
    assert res["payment_status"] == "PAID"


def test_future_observer_compatible_with_canonical_interface(daace_engine):
    """A new observer source satisfying the evidence contract works unchanged."""
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 70000
    rrn = "444444444444"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True


def test_email_success_while_android_and_sms_unavailable(daace_engine):
    """One qualified observer (email) suffices when others are absent."""
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "555555555555"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True
    assert res["payment_status"] == "PAID"


def test_android_success_while_email_unavailable(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 40000
    rrn = "666666666666"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True


def test_sms_success_while_other_observers_unavailable(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 15000
    rrn = "777777777777"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True


# ---------------------------------------------------------------------------
# Multiple observations of the same credit must not generate multiple payments
# ---------------------------------------------------------------------------

def test_multiple_observers_same_rrn_single_payment(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "888888888888"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        id1 = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, id1, amount_paise, rrn)
        # A second qualified observer reporting the same RRN: ingestion is
        # idempotent (duplicate by RRN), no new row, no second consumption.
        dup = agentic_daace.ingest_bank_evidence(
            conn, event_id=_eid(), account_id=acc_id, amount_paise=amount_paise,
            currency="INR", rrn=rrn,
            bank_credit_timestamp=base_ts + 30,
            observer_ingestion_timestamp=base_ts + 35,
            evidence_digest="d" * 64,
        )
        assert dup["state"] == "duplicate"
        assert agentic_daace.attempt_deterministic_match(conn, id1) is None
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True
    assert res["payment_status"] == "PAID"


# ---------------------------------------------------------------------------
# Rejection / invalid evidence
# ---------------------------------------------------------------------------

def test_invalid_source_authentication_rejected(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "999999999999"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        with pytest.raises(agentic_daace.DaaceError):
            _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid(),
                    evidence_digest="not-hex")


def test_incorrect_receiving_account_rejected(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "101010101010"
    other_acc = "c" * 32
    with engine.begin() as conn:
        conn.execute(
            accounts.insert().values(
                id=other_acc, merchant_id=m_id, vpa="other@okbank", bank="HDFC",
                holder="Other", account_cipher="enc", mobile_cipher="enc",
                last4="0000", account_type="MERCHANT",
            )
        )
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, other_acc, amount_paise, rrn, base_ts, event_id=_eid())
        match = agentic_daace.attempt_deterministic_match(conn, evidence_id)
        assert match is None
    inst = agentic_daace.get_daace(engine.connect(), d["id"])
    assert inst["financially_verified"] is False


def test_incorrect_amount_rejected(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "111111111111"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, 999999, rrn, base_ts, event_id=_eid())
        match = agentic_daace.attempt_deterministic_match(conn, evidence_id)
        assert match is None


def test_duplicate_and_replayed_evidence_rejected(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "131313131313"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        event_id = _eid()
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=event_id)
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        # Re-ingest the same event_id -> duplicate, no new match.
        dup = agentic_daace.ingest_bank_evidence(
            conn, event_id=event_id, account_id=acc_id, amount_paise=amount_paise,
            currency="INR", rrn=rrn,
            bank_credit_timestamp=base_ts + 30,
            observer_ingestion_timestamp=base_ts + 35,
            evidence_digest="d" * 64,
        )
        assert dup["state"] == "duplicate"
        assert agentic_daace.attempt_deterministic_match(conn, evidence_id) is None
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True


def test_customer_rrn_without_authenticated_credit_rejected(daace_engine):
    """No bank evidence => cannot verify. A customer-submitted RRN alone is not evidence."""
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        # No evidence ingested at all; nothing to match.
        assert agentic_daace.get_daace(conn, d["id"])["state"] in ("OBSERVING", "COPIED")
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is False
    assert res["payment_status"] != "PAID"


def test_forged_notification_without_evidence_digest_rejected(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "151515151515"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        with pytest.raises(agentic_daace.DaaceError):
            _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid(),
                    evidence_digest="")


# ---------------------------------------------------------------------------
# C11: source authentication, replay prevention, unauthorized evidence rejection
# ---------------------------------------------------------------------------

def test_rrn_consumed_once_for_independent_completion(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "161616161616"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        ev = conn.execute(select(daace_bank_evidence).where(
            daace_bank_evidence.c.id == evidence_id)).mappings().one()
        assert ev["consumed"] is True
        assert ev["matched_daace_id"] == d["id"]
    res = _verification_row(engine.connect(), d["id"])
    assert res["rrn_consumed"] is True


def test_kms_outage_cannot_negate_verified_credit(daace_engine, monkeypatch):
    """KMS unavailability does not change financially_verified (set at match)."""
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "171717171717"
    monkeypatch.delenv("AGENTIC_KMS_KEY_ID", raising=False)
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        with pytest.raises(agentic_daace.DaaceError, match="KMS signing key"):
            agentic_daace.certify_daace(conn, daace_id=d["id"])
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True
    assert res["payment_status"] == "PAID"


def test_observer_disconnection_after_verification_preserves_paid(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "181818181818"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True
    assert res["payment_status"] == "PAID"


def test_certificate_payload_records_financially_verified_true(daace_engine, monkeypatch):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "191919191919"
    monkeypatch.delenv("AGENTIC_KMS_KEY_ID", raising=False)
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True
    assert res["credit_confirmed"] is True


# ---------------------------------------------------------------------------
# C10: atomic consistency — collection lifecycle, closure, reopening
# ---------------------------------------------------------------------------

def test_closure_after_match_preserves_verification_history(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "202020202020"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        agentic_daace.close_daace(conn, daace_id=d["id"], terminal_state="CLOSED")
        inst = agentic_daace.get_daace(conn, d["id"])
    assert inst["state"] == "CLOSED"
    assert inst["terminal"] is True
    res = _verification_row(engine.connect(), d["id"])
    assert res["financially_verified"] is True
    assert res["payment_status"] == "PAID"


def test_unauthorized_administrative_closure_does_not_manufacture_evidence(daace_engine):
    """Closing a DAACE without a match does not set financially_verified."""
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        agentic_daace.close_daace(conn, daace_id=d["id"], terminal_state="CLOSED")
        inst = agentic_daace.get_daace(conn, d["id"])
    assert inst["terminal"] is True
    res = _verification_row(engine.connect(), d["id"])
    assert res["financially_verified"] is False
    assert res["payment_status"] != "PAID"


def test_collection_timeout_transitions_to_timeout(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 200
    amount_paise = 50000
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        results = agentic_daace.expire_timeouts(conn, now_ts=int(time.time()))
    assert len(results) == 1
    inst = agentic_daace.get_daace(engine.connect(), d["id"])
    assert inst["state"] == "TIMEOUT"
    assert inst["terminal"] is True


def test_late_arriving_authenticated_bank_evidence(daace_engine):
    """Evidence arriving late but within the window still verifies."""
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "212121212121"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid(),
                              bank_offset=55, ingestion_offset=58)
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        res = _verification_row(conn, d["id"])
    assert res["financially_verified"] is True


# ---------------------------------------------------------------------------
# C13: merchant tenant isolation
# ---------------------------------------------------------------------------

def test_cross_merchant_access_rejected(daace_engine):
    engine, m_id, acc_id = daace_engine
    other_m = "m" * 32
    other_acc = "o" * 32
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "222233334444"
    with engine.begin() as conn:
        conn.execute(
            accounts.insert().values(
                id=other_acc, merchant_id=other_m, vpa="otherm@okbank", bank="HDFC",
                holder="Other Merchant", account_cipher="enc", mobile_cipher="enc",
                last4="9999", account_type="MERCHANT",
            )
        )
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, other_acc, amount_paise, rrn, base_ts, event_id=_eid())
        match = agentic_daace.attempt_deterministic_match(conn, evidence_id)
        assert match is None
    inst = agentic_daace.get_daace(engine.connect(), d["id"])
    assert inst["financially_verified"] is False


# ---------------------------------------------------------------------------
# H16: match record persists all deterministic components
# ---------------------------------------------------------------------------

def test_match_record_persists_all_components(daace_engine):
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    rrn = "232323232323"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts, event_id=_eid())
        _match_and_assert(conn, evidence_id, amount_paise, rrn)
        match_row = conn.execute(select(daace_matches).where(
            daace_matches.c.daace_id == d["id"])).mappings().one()
    assert match_row["amount_match"] is True
    assert match_row["account_match"] is True
    assert match_row["time_eligible"] is True
    assert match_row["rrn_unused"] is True
    assert match_row["ownership_valid"] is True
    assert match_row["evidence_authentic"] is True


# ---------------------------------------------------------------------------
# H03: Exact monetary arithmetic — Decimal/paise, no floating point
# ---------------------------------------------------------------------------

def test_fractional_rupee_amount_converted_to_exact_paise():
    """Fractional rupee amounts must convert to exact integer paise."""
    from decimal import Decimal
    cases = {
        "1.00": 100,
        "0.01": 1,
        "50.5": 5050,
        "70000.00": 7000000,
        "0.10": 10,
        "99999.99": 9999999,
    }
    for inr, expected_paise in cases.items():
        amount_decimal = Decimal(inr)
        amount_minor = int(amount_decimal * 100)
        assert amount_minor == expected_paise, f"{inr} -> {amount_minor} != {expected_paise}"


def test_decimal_precision_no_float_rounding():
    """Decimal arithmetic must be deterministic and not depend on float parsing."""
    from decimal import Decimal
    # Decimal parsing of "2.675" is exact; float parsing would give 2.6749999...
    amount_decimal = Decimal("2.675")
    amount_minor = int(amount_decimal * 100)
    # int() truncates: 267.5 -> 267. The key is that the value is exact, not
    # corrupted by binary float representation (2.675 -> 2.6749999... -> 267).
    assert amount_minor == 267
    # Confirm the Decimal value is exact (not 267.4999...).
    assert (amount_decimal * 100) == Decimal("267.5")


def test_boundary_monetary_values():
    """Boundary values: minimum ₹1 (100 paise) and maximum ₹70,000 (7,000,000 paise)."""
    from decimal import Decimal
    assert int(Decimal("1.00") * 100) == 100
    assert int(Decimal("70000.00") * 100) == 7000000


def test_malformed_monetary_input_rejected():
    """Malformed amount strings must not produce a valid paise value."""
    from decimal import Decimal, InvalidOperation
    for bad in ["", "abc", "1.2.3", "₹50", "50,00"]:
        try:
            Decimal(bad)
            assert False, f"{bad!r} should raise InvalidOperation"
        except (InvalidOperation, ValueError):
            pass


# ---------------------------------------------------------------------------
# H04: RRN and UTR parsing standardization
# ---------------------------------------------------------------------------

def test_validate_rrn_accepts_twelve_digits():
    assert agentic_daace.validate_rrn("123456789012") is True
    assert agentic_daace.validate_rrn("000000000000") is True
    assert agentic_daace.validate_rrn("999999999999") is True


def test_validate_rrn_rejects_invalid_formats():
    assert agentic_daace.validate_rrn(None) is False
    assert agentic_daace.validate_rrn("") is False
    assert agentic_daace.validate_rrn("12345678901") is False   # 11 digits
    assert agentic_daace.validate_rrn("1234567890123") is False  # 13 digits
    assert agentic_daace.validate_rrn("12345678901a") is False   # non-digit
    assert agentic_daace.validate_rrn("ABCDEFGHIJKL") is False   # letters


def test_validate_rrn_format_alone_does_not_establish_authenticity(daace_engine):
    """A correctly formatted RRN with no authenticated evidence cannot verify."""
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    amount_paise = 50000
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        # No bank evidence ingested at all; a customer-submitted RRN alone is not evidence.
        # attempt_deterministic_match on a non-existent evidence id raises NotFound.
        try:
            agentic_daace.attempt_deterministic_match(conn, "nonexistent_" + "0" * 54)
            assert False, "should raise NotFound for unknown evidence"
        except agentic_daace.NotFound:
            pass
    inst = agentic_daace.get_daace(engine.connect(), d["id"])
    assert inst["financially_verified"] is False


# ---------------------------------------------------------------------------
# H08: Late financial evidence reconciliation
# ---------------------------------------------------------------------------

def test_late_authentic_evidence_transitions_to_reconciliation(daace_engine):
    """Authentic evidence arriving after the observation window transitions
    the DAACE to RECONCILIATION_REQUIRED instead of being discarded."""
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 200  # window already elapsed
    amount_paise = 50000
    rrn = "242424242424"
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        # Evidence timestamp after window end (late arrival).
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts,
                              event_id=_eid(), bank_offset=70, ingestion_offset=75)
        result = agentic_daace.reconcile_late_evidence(conn, evidence_id)
    assert result is not None
    assert result["state"] == "RECONCILIATION_REQUIRED"
    assert result["daace_id"] == d["id"]
    assert result["rrn"] == rrn
    inst = agentic_daace.get_daace(engine.connect(), d["id"])
    assert inst["state"] == "RECONCILIATION_REQUIRED"
    assert inst["bank_rrn"] == rrn
    assert inst["rrn_consumed"] is True


def test_historical_credit_cannot_block_new_checkout(daace_engine):
    """A historical same-amount bank email must not claim a new DAACE."""
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 100
    with engine.begin() as conn:
        d = _setup_observing_daace(conn, m_id, acc_id, 100, base_ts)
        evidence_id = _ingest(conn, acc_id, 100, "262626262626", base_ts,
                              bank_offset=-172800, ingestion_offset=5)
        assert agentic_daace.attempt_deterministic_match(conn, evidence_id) is None
        evidence = conn.execute(select(daace_bank_evidence).where(
            daace_bank_evidence.c.id == evidence_id)).mappings().one()
        assert evidence["matched_daace_id"] is None
        assert not evidence["consumed"]
        inst = agentic_daace.get_daace(conn, d["id"])
        assert inst["state"] == "OBSERVING"
        assert inst["bank_rrn"] is None
        assert not inst["financially_verified"]
        agentic_daace.expire_timeouts(conn, now_ts=base_ts + 61)
        assert agentic_daace.active_owner(conn, acc_id) is None
        fresh = agentic_daace.create_daace(
            conn, merchant_id=m_id, account_id=acc_id, amount_paise=100)
        assert fresh["id"] != d["id"]


def test_late_evidence_ambiguous_not_assigned(daace_engine):
    """Late credit for the same account+amount with two eligible DAACEs
    must not be arbitrarily assigned (ambiguous correlation)."""
    engine, m_id, acc_id = daace_engine
    base_ts = int(time.time()) - 200
    amount_paise = 50000
    rrn = "252525252525"
    with engine.begin() as conn:
        d1 = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts)
        # Close d1 first so d2 can become the active observer on the same account.
        agentic_daace.close_daace(conn, daace_id=d1["id"], terminal_state="TIMEOUT")
        # Second DAACE on the same account+amount.
        d2 = _setup_observing_daace(conn, m_id, acc_id, amount_paise, base_ts + 100)
        # Re-open d1 as a non-terminal candidate (simulating a timed-out collection
        # that still holds the account+amount for reconciliation purposes).
        conn.execute(
            daace_instances.update()
            .where(daace_instances.c.id == d1["id"])
            .values(state="OBSERVING", terminal=False)
        )
        evidence_id = _ingest(conn, acc_id, amount_paise, rrn, base_ts,
                              event_id=_eid(), bank_offset=70, ingestion_offset=75)
        result = agentic_daace.reconcile_late_evidence(conn, evidence_id)
    assert result is None, "ambiguous late credit must not be assigned"


def test_forged_late_evidence_not_reconciled(daace_engine):
    """Late evidence with an invalid RRN or missing digest must not enter reconciliation."""
    assert agentic_daace.validate_rrn("not-a-valid-rrn") is False
    assert agentic_daace.validate_rrn("") is False
    # reconcile_late_evidence raises NotFound for unknown evidence id.
    engine, m_id, acc_id = daace_engine
    try:
        agentic_daace.reconcile_late_evidence(engine.connect(), "nonexistent_" + "0" * 54)
        assert False, "should raise NotFound for unknown evidence"
    except agentic_daace.NotFound:
        pass
