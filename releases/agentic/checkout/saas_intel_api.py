"""DISHA 8.2 Enterprise SaaS Intelligence & Ledger APIs (strict tenant isolation)."""
from __future__ import annotations

import json
import os
import time
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy import func, select

from checkout.agentic_api import (
    DAILY_COLLECTION_LIMIT_PAISE,
    Merchant,
    _reset_daily_if_needed,
    require_owner,
)
from checkout.agentic_storage import (
    accounts,
    agent_sessions,
    credit_events,
    devices,
    orders,
    settlement_states,
    upi_health,
    upi_rotation_log,
    workers,
)

router = APIRouter(prefix="/api", tags=["disha-saas-intel"])


@router.get("/merchant/overview", response_model=dict)
def merchant_overview(request: Request, identity: Merchant) -> dict[str, Any]:
    """Return authoritative merchant financial & operational overview derived from DB."""
    now_ts = int(time.time())
    with request.app.state.engine.connect() as conn:
        order_rows = conn.execute(
            select(orders).where(orders.c.merchant_id == identity).order_by(orders.c.created.desc())
        ).mappings().all()

        order_ids = [r["id"] for r in order_rows]
        settlements_by_id: dict[str, dict] = {}
        if order_ids:
            s_rows = conn.execute(
                select(settlement_states).where(settlement_states.c.order_id.in_(order_ids))
            ).mappings().all()
            settlements_by_id = {s["order_id"]: dict(s) for s in s_rows}

        acc_rows = conn.execute(
            select(accounts).where(accounts.c.merchant_id == identity)
        ).mappings().all()
        dev_rows = conn.execute(
            select(devices).where(devices.c.merchant_id == identity)
        ).mappings().all()

        acc_ids = [a["id"] for a in acc_rows]
        agent_rows = []
        if acc_ids:
            agent_rows = conn.execute(
                select(agent_sessions).where(agent_sessions.c.account_id.in_(acc_ids))
            ).mappings().all()

    verified_count = 0
    verified_paise = 0
    pending_count = 0
    failed_count = 0
    reversed_count = 0
    exception_count = 0
    daily_buckets: dict[str, int] = defaultdict(int)

    for row in order_rows:
        st = settlements_by_id.get(row["id"], {})
        state = st.get("state") or row["status"]
        amt = int(row["amount_minor"] or 0)
        day_key = datetime.fromtimestamp(int(row["created"]), tz=timezone.utc).strftime("%d %b")

        if state in ("VERIFIED", "SETTLED", "CONFIRMED", "FINANCIALLY_VERIFIED"):
            verified_count += 1
            verified_paise += amt
            daily_buckets[day_key] += amt
        elif state in ("FAILED", "EXPIRED"):
            failed_count += 1
        elif state == "REVERSED":
            reversed_count += 1
        elif state in ("REVIEW_REQUIRED", "EXCEPTION", "DETAILS_INCOMPLETE"):
            exception_count += 1
            pending_count += 1
        else:
            pending_count += 1

    online_devices = sum(1 for d in dev_rows if d["state"] == "ONLINE")
    daily_series = [{"date": k, "amount_paise": v} for k, v in list(daily_buckets.items())[:14]]
    daily_series.reverse()

    return {
        "merchant_id": identity,
        "generated_at": now_ts,
        "total_collections_paise": verified_paise,
        "verified_payments": verified_count,
        "pending_payments": pending_count,
        "failed_transactions": failed_count,
        "reversed_transactions": reversed_count,
        "reconciliation_exceptions": exception_count,
        "registered_upi_accounts": len(acc_rows),
        "android_devices": {
            "total": len(dev_rows),
            "online": online_devices,
            "connected": online_devices > 0,
        },
        "assigned_agents": len(agent_rows),
        "daily_series": daily_series,
    }


@router.get("/merchant/ledger", response_model=dict)
def merchant_ledger(request: Request, identity: Merchant) -> dict[str, Any]:
    """Return chronological double-entry ledger view with running balance."""
    with request.app.state.engine.connect() as conn:
        order_rows = conn.execute(
            select(orders).where(orders.c.merchant_id == identity).order_by(orders.c.created.asc())
        ).mappings().all()
        acc_rows = conn.execute(
            select(accounts).where(accounts.c.merchant_id == identity)
        ).mappings().all()
        vpa_by_acc = {a["id"]: a["vpa"] for a in acc_rows}

        order_ids = [r["id"] for r in order_rows]
        settlements_by_id: dict[str, dict] = {}
        if order_ids:
            s_rows = conn.execute(
                select(settlement_states).where(settlement_states.c.order_id.in_(order_ids))
            ).mappings().all()
            settlements_by_id = {s["order_id"]: dict(s) for s in s_rows}

    running_paise = 0
    entries: list[dict[str, Any]] = []
    for row in order_rows:
        st = settlements_by_id.get(row["id"], {})
        state = st.get("state") or row["status"]
        amt = int(row["amount_minor"] or 0)
        is_verified = state in ("VERIFIED", "SETTLED", "CONFIRMED", "FINANCIALLY_VERIFIED")
        is_reversed = state == "REVERSED"
        direction = "DEBIT" if is_reversed else "CREDIT"

        if is_verified:
            running_paise += amt
        elif is_reversed:
            running_paise = max(0, running_paise - amt)

        entries.append({
            "order_id": row["id"],
            "timestamp": int(row["created"]),
            "direction": direction,
            "amount_paise": amt,
            "running_balance_paise": running_paise,
            "account_vpa": vpa_by_acc.get(row["account_id"], "—"),
            "reference": row["id"][:12],
            "evidence_status": st.get("state") or row["status"],
            "reconciliation_state": "RECONCILED" if is_verified else ("REVERSED" if is_reversed else "PENDING"),
        })

    entries.reverse()
    return {
        "merchant_id": identity,
        "opening_balance_paise": 0,
        "closing_balance_paise": running_paise,
        "entries": entries[:200],
    }


@router.get("/superadmin/n8n/workflows", response_model=dict, dependencies=[Depends(require_owner)])
def superadmin_n8n_workflows() -> dict[str, Any]:
    """Read-only n8n workflow inventory (redacts credentials/secrets)."""
    base_url = os.getenv("N8N_API_URL", "").strip().rstrip("/")
    api_key = os.getenv("N8N_API_KEY", "").strip()
    if not base_url or not api_key:
        return {"available": False, "reason": "n8n management API not configured", "workflows": []}

    try:
        req = urllib.request.Request(
            f"{base_url}/api/v1/workflows?limit=50",
            headers={"X-N8N-API-KEY": api_key, "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        items = [
            {
                "id": w.get("id"),
                "name": w.get("name"),
                "active": bool(w.get("active")),
                "updatedAt": w.get("updatedAt"),
                "versionId": w.get("versionId"),
            }
            for w in payload.get("data", [])
        ]
        return {"available": True, "workflows": items}
    except Exception:
        return {"available": False, "reason": "n8n management API unreachable", "workflows": []}


@router.get("/superadmin/api-telemetry", response_model=dict, dependencies=[Depends(require_owner)])
def superadmin_api_telemetry(request: Request) -> dict[str, Any]:
    """Return live FastAPI route inventory and OpenTelemetry instrumentation state."""
    endpoints = []
    for route in request.app.routes:
        path = getattr(route, "path", None)
        methods = sorted(getattr(route, "methods", set()) or [])
        if path and path.startswith("/api"):
            endpoints.append({
                "path": path,
                "methods": [m for m in methods if m not in {"HEAD", "OPTIONS"}],
                "name": getattr(route, "name", ""),
            })

    endpoints.sort(key=lambda e: e["path"])
    return {
        "service": "DISHA 8.2 Agentic Backend",
        "endpoint_count": len(endpoints),
        "endpoints": endpoints,
        "opentelemetry_configured": bool(os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")),
    }


def _build_upi_intel_payload(conn, merchant_filter: str | None) -> dict[str, Any]:
    now_ts = int(time.time())
    today_start = now_ts - (now_ts % 86400)

    acc_stmt = select(accounts)
    health_stmt = select(upi_health)
    worker_stmt = select(workers)
    rot_stmt = select(upi_rotation_log).order_by(upi_rotation_log.c.created.desc()).limit(50)
    ord_stmt = select(orders)
    ce_stmt = select(credit_events)

    if merchant_filter is not None:
        acc_stmt = acc_stmt.where(accounts.c.merchant_id == merchant_filter)
        health_stmt = health_stmt.where(upi_health.c.merchant_id == merchant_filter)
        worker_stmt = worker_stmt.where(workers.c.merchant_id == merchant_filter)
        rot_stmt = rot_stmt.where(upi_rotation_log.c.merchant_id == merchant_filter)
        ord_stmt = ord_stmt.where(orders.c.merchant_id == merchant_filter)
        ce_stmt = ce_stmt.where(credit_events.c.merchant_id == merchant_filter)

    acc_rows = conn.execute(acc_stmt).mappings().all()
    health_by_vpa = {
        h["upi_id"]: _reset_daily_if_needed(dict(h), now_ts)
        for h in conn.execute(health_stmt).mappings().all()
    }
    workers_by_vpa = {w["upi_id"]: dict(w) for w in conn.execute(worker_stmt).mappings().all() if w.get("upi_id")}
    rot_rows = [dict(r) for r in conn.execute(rot_stmt).mappings().all()]
    ord_rows = conn.execute(ord_stmt).mappings().all()
    ce_rows = conn.execute(ce_stmt).mappings().all()

    ord_ids = [o["id"] for o in ord_rows]
    st_by_id: dict[str, dict] = {}
    if ord_ids:
        for s in conn.execute(select(settlement_states).where(settlement_states.c.order_id.in_(ord_ids))).mappings().all():
            st_by_id[s["order_id"]] = dict(s)

    attempted_paise = 0
    pending_paise = 0
    verified_paise = 0
    p2p_today_paise = 0
    for o in ord_rows:
        amt = int(o["amount_minor"] or 0)
        attempted_paise += amt
        st = st_by_id.get(o["id"], {})
        state = st.get("state") or o["status"]
        if state in ("VERIFIED", "SETTLED", "CONFIRMED", "FINANCIALLY_VERIFIED"):
            verified_paise += amt
        elif o["status"] in ("AWAITING_PAYMENT", "PENDING"):
            pending_paise += amt
        if (o.get("mode") or "P2P") == "P2P" and int(o["created"]) >= today_start and o["status"] != "EXPIRED":
            p2p_today_paise += amt

    observed_paise = sum(int(c["amount_paise"] or 0) for c in ce_rows)

    enriched_accounts = []
    for a in acc_rows:
        vpa = a["vpa"]
        h = health_by_vpa.get(vpa, {})
        w = workers_by_vpa.get(vpa, {})
        cooldown_until = int(h.get("cooldown_until") or 0)
        penalty_until = int(h.get("penalty_until") or 0)
        if h.get("blacklisted"):
            health_status = "BLACKLISTED"
        elif penalty_until > now_ts:
            health_status = "PENALIZED"
        elif cooldown_until > now_ts:
            health_status = "COOLDOWN"
        else:
            health_status = "HEALTHY"

        enriched_accounts.append({
            "id": a["id"],
            "merchant_id": a["merchant_id"],
            "vpa": vpa,
            "holder": a["holder"],
            "bank": a["bank"],
            "last4": a["last4"],
            "account_type": a["account_type"],
            "mcc": a["mcc"],
            "health_status": health_status,
            "daily_count": int(h.get("daily_count") or 0),
            "daily_volume_paise": int(h.get("daily_volume") or 0),
            "success_rate": float(h.get("success_rate") if h.get("success_rate") is not None else 1.0),
            "cooldown_until": cooldown_until,
            "penalty_until": penalty_until,
            "device_id": w.get("device_id"),
            "worker_status": w.get("status"),
        })

    return {
        "summary": {
            "attempted_volume_paise": attempted_paise,
            "observed_credits_paise": observed_paise,
            "pending_verification_paise": pending_paise,
            "verified_collections_paise": verified_paise,
            "p2p_daily_used_paise": p2p_today_paise,
            "p2p_daily_limit_paise": DAILY_COLLECTION_LIMIT_PAISE,
        },
        "accounts": enriched_accounts,
        "rotation_log": rot_rows,
    }


@router.get("/merchant/upi-intelligence", response_model=dict)
def merchant_upi_intelligence(request: Request, identity: Merchant) -> dict[str, Any]:
    """Tenant-isolated UPI account health, routing audit log, and separated volume breakdown."""
    with request.app.state.engine.connect() as conn:
        return _build_upi_intel_payload(conn, identity)


@router.get("/superadmin/upi-intelligence", response_model=dict, dependencies=[Depends(require_owner)])
def superadmin_upi_intelligence(request: Request) -> dict[str, Any]:
    """Platform-wide UPI account health, routing audit log, and P2P/P2M limit compliance."""
    with request.app.state.engine.connect() as conn:
        return _build_upi_intel_payload(conn, None)


@router.post("/merchant/accounts/validate-sheet", response_model=dict)
async def merchant_validate_account_sheet(identity: Merchant, file: UploadFile = File(...)) -> dict[str, Any]:
    """Parse and validate CSV/XLSX UPI account sheet with formula-injection protection."""
    import csv
    import io
    import re

    name = (file.filename or "").lower()
    data = await file.read()
    if len(data) > 1024 * 1024:
        raise HTTPException(413, "File exceeds 1 MB limit")

    rows: list[dict[str, Any]] = []
    if name.endswith(".csv"):
        try:
            rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
        except Exception as exc:
            raise HTTPException(422, "Invalid CSV file") from exc
    elif name.endswith(".xlsx"):
        from openpyxl import load_workbook
        try:
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
            sheet = book.active
            it = sheet.iter_rows(values_only=True)
            header = [str(v).strip() if v is not None else "" for v in next(it)]
            for vals in it:
                if all(v is None for v in vals):
                    continue
                if any(isinstance(v, str) and v.startswith("=") for v in vals):
                    raise HTTPException(422, "Spreadsheet formulas are rejected for security")
                rows.append(dict(zip(header, vals)))
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(422, "Invalid XLSX file") from exc
    else:
        raise HTTPException(415, "Upload a .csv or .xlsx file")

    validated = []
    for idx, r in enumerate(rows[:500]):
        vpa = str(r.get("upi_id") or r.get("vpa") or "").strip().lower()
        mode = str(r.get("mode") or r.get("account_type") or "P2P").strip().upper()
        mcc = str(r.get("mcc") or "").strip()
        if not re.fullmatch(r"^[A-Za-z0-9_.-]{2,256}@[A-Za-z0-9_.-]{2,64}$", vpa):
            raise HTTPException(422, f"Row {idx + 1}: Invalid VPA")
        if mode in ("P2P", "PERSONAL") and mcc:
            raise HTTPException(422, f"Row {idx + 1}: MCC is prohibited for P2P accounts")
        if mcc and not re.fullmatch(r"[0-9]{4}", mcc):
            raise HTTPException(422, f"Row {idx + 1}: Invalid 4-digit MCC")
        validated.append({"upi_id": vpa, "mode": mode, "mcc": mcc or None})

    return {"merchant_id": identity, "valid_rows": len(validated), "rows": validated}
