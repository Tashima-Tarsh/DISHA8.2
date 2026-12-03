"""Read-only, authenticated owner operations data; never asserts payment settlement."""
import os
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select, text

from checkout.agentic_api import callback_endpoint, require_owner
from checkout.agentic_storage import (
    accounts, agent_sessions, audit, jobs, merchants, orders,
    receipt_observations, settlement_states, evidence_consumption,
    daace_instances, daace_certificates, callback_outbox, DAACE_OBSERVATION_WINDOW_SECONDS,
)

router = APIRouter(prefix="/api/owner", dependencies=[Depends(require_owner)])
LIMIT = 100


def rows(conn, statement):
    return [dict(row) for row in conn.execute(statement.limit(LIMIT)).mappings()]


def external_callback_status(conn):
    """Configuration only; never report untested delivery as healthy."""
    destinations = set(conn.scalars(select(merchants.c.callback_url).where(
        merchants.c.callback_url.is_not(None))))
    destinations = {url for url in destinations if url and url.strip()}
    if not destinations:
        return "NOT_REQUIRED"
    for url in destinations:
        try:
            callback_endpoint(url)
        except ValueError:
            return "CONFIGURATION_REQUIRED"
    return "CONFIGURED"


def first_party_callback_status():
    destination = os.getenv("AGENTIC_TEST_CALLBACK_URL", "").strip()
    if destination != "https://checkout.disha8-2.thenitishkr.in/api/callbacks/credit":
        return "CONFIGURATION_REQUIRED"
    try:
        callback_endpoint(destination)
    except ValueError:
        return "CONFIGURATION_REQUIRED"
    return "CONFIGURED"


def daace_history(conn, merchant_identity=None):
    """Bounded read-only history; no change to payment or delivery outcomes."""
    statement = select(
        daace_instances.c.id.label("session_id"),
        daace_instances.c.merchant_id,
        daace_instances.c.amount_paise, daace_instances.c.currency,
        daace_instances.c.state, daace_instances.c.terminal,
        daace_instances.c.created_at, daace_instances.c.updated_at,
        daace_instances.c.closed_at, daace_certificates.c.certified_at,
        daace_certificates.c.rrn.label("certified_rrn"),
    ).outerjoin(daace_certificates,
        daace_certificates.c.daace_id == daace_instances.c.id)
    if merchant_identity is not None:
        statement = statement.where(daace_instances.c.merchant_id == merchant_identity)
    sessions = rows(conn, statement.order_by(daace_instances.c.created_at.desc(), daace_instances.c.id.desc()))
    session_merchants = {s["session_id"]: s["merchant_id"] for s in sessions}
    callbacks = {}
    if sessions:
        for e in conn.execute(select(callback_outbox.c.daace_id, callback_outbox.c.merchant_id,
            callback_outbox.c.delivered_at, callback_outbox.c.dead_lettered_at)
            .where(callback_outbox.c.daace_id.in_(session_merchants))).mappings():
            if session_merchants.get(e["daace_id"]) == e["merchant_id"]:
                callbacks.setdefault(e["daace_id"], []).append(e)
    for session in sessions:
        events = callbacks.get(session["session_id"], [])
        session.pop("merchant_id")
        session["evidence_status"] = (
            "BANK_CREDIT_CERTIFIED" if session["certified_at"] is not None else
            "TIMEOUT" if session["state"] == "TIMEOUT" else "NO_CERTIFICATE")
        session["callback_status"] = (
            "NOT_RECORDED" if not events else
            "DELIVERED" if all(e["delivered_at"] is not None for e in events) else
            "FAILED" if any(e["dead_lettered_at"] is not None for e in events) else
            "NOT_DELIVERED")
    return {"rows": sessions, "generated_at": int(time.time()), "limit": LIMIT}


@router.get("/dashboard/{tab}")
def dashboard(request: Request, tab: str):
    engine = request.app.state.engine
    with engine.connect() as conn:
        if tab == "daace":
            return daace_history(conn)
        if tab == "audit":
            data = rows(conn, select(audit.c.id, audit.c.event, audit.c.created)
                .order_by(audit.c.created.desc(), audit.c.id.desc()))
            return {"rows": data, "note": "Latest recorded audit events; not a security assessment."}
        if tab == "transactions":
            data = rows(conn, select(orders.c.id, merchants.c.name.label("merchant"),
                orders.c.amount_minor, orders.c.status, orders.c.created)
                .join(merchants, merchants.c.id == orders.c.merchant_id)
                .order_by(orders.c.created.desc()))
            return {"rows": data, "note": "Latest 100 payment requests, not confirmed receipts."}
        if tab == "trust":
            data = rows(conn, select(receipt_observations.c.order_id,
                receipt_observations.c.decision, receipt_observations.c.created,
                receipt_observations.c.expires).order_by(receipt_observations.c.created.desc()))
            return {"rows": data, "note": "Receipt observations are not independent financial proof."}
        if tab == "ledger":
            data = rows(conn, select(orders.c.id, orders.c.amount_minor,
                orders.c.status, settlement_states.c.state, settlement_states.c.observed_minor,
                settlement_states.c.updated).outerjoin(settlement_states,
                settlement_states.c.order_id == orders.c.id).order_by(orders.c.created.desc()))
            return {"rows": data, "note": "Reconciliation states only; not a double-entry accounting ledger."}
        if tab in ("analytics", "overview"):
            data = rows(conn, select(orders.c.status, func.count().label("count"),
                func.sum(orders.c.amount_minor).label("requested_minor")).group_by(orders.c.status))
            return {"rows": data, "note": "Requested amounts grouped by order state, not collected revenue."}
        if tab == "infrastructure":
            conn.execute(text("SELECT 1"))
            return {"rows": [{"component": "Agentic Pay API", "state": "RESPONDING"},
                {"component": "Database", "state": "QUERY_OK"},
                {"component": "Android runtime", "state": "NOT_CONNECTED"}],
                "note": "Live application/database probe. External service health is not measured here."}
        if tab == "integrations":
            data = rows(conn, select(jobs.c.order_id, jobs.c.attempts, jobs.c.dispatched,
                jobs.c.retry_at).order_by(jobs.c.created.desc()))
            return {"rows": data, "external_callback_status": external_callback_status(conn),
                "internal_checkout_requires_external_callback": False,
                "first_party_callback_status": first_party_callback_status(),
                "note": "n8n configuration: " + ("configured" if os.getenv("AGENTIC_N8N_WEBHOOK") and os.getenv("AGENTIC_N8N_TOKEN") else "not configured") + ". Job records do not prove external execution."}
        if tab == "requests":
            data = rows(conn, select(agent_sessions.c.agent_id, agent_sessions.c.state,
                agent_sessions.c.expires).where(agent_sessions.c.state == "AUTH_REQUIRED"))
            return {"rows": data, "note": "Account agents requiring authorization; no separate access-request workflow exists."}
        if tab == "incidents":
            data = rows(conn, select(jobs.c.order_id, jobs.c.attempts, jobs.c.retry_at)
                .where(jobs.c.attempts > 0, jobs.c.dispatched == 0).order_by(jobs.c.retry_at.desc()))
            return {"rows": data, "note": "Undispatched jobs with attempts. This is not a complete application error log."}
        if tab == "settings":
            return {"rows": [{"setting": "Email login", "state": "CONFIGURED" if getattr(request.app.state, "password_login", None) else "UNAVAILABLE"},
                {"setting": "Android runtime", "state": "NOT_CONNECTED"},
                {"setting": "DAACE observation window seconds", "state": DAACE_OBSERVATION_WINDOW_SECONDS}],
                "note": "Read-only effective settings. No secrets are returned."}
    raise HTTPException(404, "Unknown dashboard tab")
