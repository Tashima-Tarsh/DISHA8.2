"""DISHA 8.2 Enterprise SaaS Intelligence & Ledger APIs (strict tenant isolation).

All dashboard data is derived from actual database records, DACP adapter
state, and real upstream service queries. No hardcoded operational metrics,
no synthetic payment evidence, no fake agent activity.
"""

from __future__ import annotations

import json
import os
import secrets
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy import func, select

from checkout.android_bridge import android_bridge
from checkout.agentic_api import (
    DAILY_COLLECTION_LIMIT_PAISE,
    Merchant,
    _reset_daily_if_needed,
    require_owner,
)
from checkout.agentic_storage import (
    accounts,
    agent_sessions,
    callback_outbox,
    credit_events,
    daace_instances,
    daace_certificates,
    daace_bank_evidence,
    email_test_config,
    email_test_observations,
    email_unassigned_credits,
    email_credit_details,
    devices,
    orders,
    settlement_states,
    upi_health,
    upi_rotation_log,
    workers,
)

router = APIRouter(prefix="/api", tags=["disha-saas-intel"])


def _now_ts() -> int:
    return int(time.time())


def _query_n8n_workflows() -> Optional[list[dict]]:
    """Query real n8n API for workflow inventory. Returns None if not configured."""
    base_url = os.getenv("N8N_API_URL", "").strip().rstrip("/")
    api_key = os.getenv("N8N_API_KEY", "").strip()
    if not base_url or not api_key:
        return None
    try:
        req = urllib.request.Request(
            f"{base_url}/api/v1/workflows?limit=50",
            headers={"X-N8N-API-KEY": api_key, "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        items = []
        for w in payload.get("data", []):
            items.append({
                "id": str(w.get("id", "")),
                "name": str(w.get("name", "")),
                "active": bool(w.get("active")),
                "updatedAt": w.get("updatedAt"),
                "versionId": w.get("versionId"),
            })
        return items
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, json.JSONDecodeError):
        return None


# ------------------------------------------------------------------
# Merchant overview - derived from real DB records
# ------------------------------------------------------------------

@router.get("/merchant/overview", response_model=dict)
def merchant_overview(request: Request, identity: Merchant) -> dict[str, Any]:
    """Return authoritative merchant financial & operational overview derived from DB."""
    now_ts = _now_ts()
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


# ------------------------------------------------------------------
# Merchant ledger - derived from real DB records
# ------------------------------------------------------------------

@router.get("/merchant/email-observer/status", response_model=dict)
def merchant_email_observer(request: Request, identity: Merchant) -> dict[str, Any]:
    """Expose only the observer assigned to the authenticated merchant's account."""
    with request.app.state.engine.connect() as conn:
        row = conn.execute(select(email_test_config.c.status, email_test_config.c.last_poll,
            accounts.c.vpa).join(accounts, accounts.c.id == email_test_config.c.account_id)
            .where(accounts.c.merchant_id == identity)).mappings().first()
    return {"is_configured": row is not None, "status": row["status"] if row else "NOT_CONFIGURED",
            "last_sync_timestamp": row["last_poll"] if row else None,
            "receiving_vpa": row["vpa"] if row else None}


@router.get("/merchant/daace-history", response_model=dict)
def merchant_daace_history(request: Request, identity: Merchant) -> dict[str, Any]:
    from checkout.agentic_owner_dashboard import daace_history
    with request.app.state.engine.connect() as conn:
        return daace_history(conn, merchant_identity=identity)


@router.get("/merchant/ledger", response_model=dict)
def merchant_ledger(request: Request, identity: Merchant) -> dict[str, Any]:
    """Preserve order history and expose bank credits without changing their settlement status."""
    from checkout.email_test_pilot import payment_reference
    with request.app.state.engine.connect() as conn:
        order_rows = conn.execute(select(orders).where(orders.c.merchant_id == identity)).mappings().all()
        acc_rows = conn.execute(select(accounts.c.id, accounts.c.vpa).where(accounts.c.merchant_id == identity)).mappings().all()
        vpa_by_acc = {a["id"]: a["vpa"] for a in acc_rows}
        acc_ids = list(vpa_by_acc)
        order_ids = [r["id"] for r in order_rows]
        settlements = {s["order_id"]: s for s in conn.execute(select(settlement_states)
            .where(settlement_states.c.order_id.in_(order_ids))).mappings()}
        observations = {s["order_id"]: s for s in conn.execute(select(email_test_observations)
            .where(email_test_observations.c.order_id.in_(order_ids),
                   email_test_observations.c.account_id.in_(acc_ids))).mappings()}
        names = {(s["account_id"], s["reference"], s["message_digest"]): s["payer_name"]
                 for s in conn.execute(select(email_credit_details)
                    .where(email_credit_details.c.account_id.in_(acc_ids))).mappings()}
        credits = conn.execute(select(email_unassigned_credits)
            .where(email_unassigned_credits.c.account_id.in_(acc_ids))).mappings().all()
        instances = conn.execute(select(daace_instances).where(
            daace_instances.c.merchant_id == identity, daace_instances.c.account_id.in_(acc_ids))).mappings().all()
        certificate_times = dict(conn.execute(select(daace_certificates.c.daace_id, daace_certificates.c.certified_at)
            .join(daace_instances, daace_instances.c.id == daace_certificates.c.daace_id)
            .where(daace_instances.c.merchant_id == identity, daace_instances.c.account_id.in_(acc_ids))).all())
        evidence = conn.execute(select(daace_bank_evidence)
            .where(daace_bank_evidence.c.account_id.in_(acc_ids))).mappings().all()
    entries = []
    seen = set()
    def payer(account, rrn, digest):
        return names.get((account, rrn, digest))
    def add(account, identifier, timestamp, amount, state, rrn=None, digest=None,
            reconciliation="PENDING", direction="CREDIT", timestamp_source="Checkout created",
            record_kind="BANK_CREDIT", rail=None):
        entries.append({"order_id": identifier, "timestamp": int(timestamp),
            "timestamp_source": timestamp_source, "record_kind": record_kind, "rail": rail,
            "direction": direction, "amount_paise": int(amount),
            "account_vpa": vpa_by_acc.get(account, "-"), "reference": rrn or "-",
            "payer_name": payer(account, rrn, digest), "evidence_status": state,
            "reconciliation_state": reconciliation})
        if rrn:
            seen.add((account, rrn))
    for row in order_rows:
        st = settlements.get(row["id"], {})
        state = st.get("state") or row["status"]
        obs = observations.get(row["id"])
        if obs and (obs["account_id"] != row["account_id"] or
                    obs["order_reference"] != payment_reference(row["id"]) or
                    obs["amount_minor"] != row["amount_minor"]):
            obs = None
        verified = state in ("VERIFIED", "SETTLED", "CONFIRMED", "FINANCIALLY_VERIFIED")
        reversed_ = state == "REVERSED"
        add(row["account_id"], row["id"], obs["sent_at"] if obs else row["created"],
            row["amount_minor"], state, obs["reference"] if obs else None,
            obs["message_digest"] if obs else None,
            "RECONCILED" if verified else "REVERSED" if reversed_ else "PENDING",
            "DEBIT" if reversed_ else "CREDIT", "Bank email time" if obs else "Checkout created",
            record_kind="CHECKOUT_ORDER", rail=row["mode"])
    evidence_by_match = {e["matched_daace_id"]: e for e in evidence if e["matched_daace_id"]}
    for row in instances:
        ev = evidence_by_match.get(row["id"])
        rrn = row["bank_rrn"]
        if rrn and (row["account_id"], rrn) in seen:
            continue
        add(row["account_id"], row["id"], row["bank_credit_timestamp"] or row["created_at"],
            row["amount_paise"], row["state"], rrn, ev["evidence_digest"] if ev else None,
            "OBSERVED" if rrn else "PENDING", timestamp_source="Recorded bank alert time" if rrn else "Checkout created",
            record_kind="DAACE_SESSION")
        entries[-1]["daace_certified_at"] = certificate_times.get(row["id"])
    for row in credits:
        if (row["account_id"], row["reference"]) not in seen:
            add(row["account_id"], row["reference"], row["sent_at"], row["amount_minor"],
                "UNASSIGNED_BANK_CREDIT", row["reference"], row["message_digest"],
                "UNMATCHED", timestamp_source="Bank email time")
    for obs in observations.values():
        if (obs["account_id"], obs["reference"]) not in seen:
            add(obs["account_id"], obs["reference"], obs["sent_at"], obs["amount_minor"],
                "UNASSIGNED_BANK_CREDIT", obs["reference"], obs["message_digest"],
                "UNMATCHED", timestamp_source="Bank email time")
    for ev in evidence:
        if ev["rrn"] and (ev["account_id"], ev["rrn"]) not in seen:
            add(ev["account_id"], ev["id"], ev["bank_credit_timestamp"], ev["amount_paise"],
                "BANK_CREDIT_OBSERVED", ev["rrn"], ev["evidence_digest"], "UNMATCHED",
                timestamp_source="Recorded bank alert time")
    running_paise = 0
    entries.sort(key=lambda item: (item["timestamp"], item["order_id"]))
    for entry in entries:
        if entry["reconciliation_state"] == "RECONCILED":
            running_paise += entry["amount_paise"]
        elif entry["reconciliation_state"] == "REVERSED":
            running_paise = max(0, running_paise - entry["amount_paise"])
        entry["running_balance_paise"] = running_paise
    return {"merchant_id": identity, "opening_balance_paise": 0,
            "closing_balance_paise": running_paise, "entries": list(reversed(entries))}


# ------------------------------------------------------------------
# n8n workflows - real n8n API query, no hardcoded data
# ------------------------------------------------------------------

@router.get("/superadmin/n8n/workflows", response_model=dict, dependencies=[Depends(require_owner)])
def superadmin_n8n_workflows() -> dict[str, Any]:
    """n8n workflow inventory queried from real n8n API."""
    workflows = _query_n8n_workflows()
    if workflows is None:
        return {
            "available": False,
            "orchestrator_status": "NOT_CONFIGURED",
            "editor_url": None,
            "workflows": [],
            "reason": "N8N_API_URL and N8N_API_KEY not configured",
        }
    return {
        "available": True,
        "orchestrator_status": "CONNECTED",
        "editor_url": os.getenv("N8N_API_URL", ""),
        "workflows": workflows,
        "total_active": sum(1 for workflow in workflows if workflow.get("active")),
    }


@router.post("/superadmin/n8n/trigger/{workflow_id}", response_model=dict, dependencies=[Depends(require_owner)])
def trigger_n8n_workflow(workflow_id: str) -> dict[str, Any]:
    """Trigger real n8n workflow execution."""
    base_url = os.getenv("N8N_API_URL", "").strip().rstrip("/")
    api_key = os.getenv("N8N_API_KEY", "").strip()
    if not base_url or not api_key:
        raise HTTPException(409, "n8n not configured: N8N_API_URL and N8N_API_KEY required")
    now_ts = _now_ts()
    try:
        req = urllib.request.Request(
            f"{base_url}/api/v1/workflows/{workflow_id}/execute",
            data=json.dumps({}).encode("utf-8"),
            headers={
                "X-N8N-API-KEY": api_key,
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        execution_id = str(payload.get("id", secrets.token_hex(8)))
        return {
            "ok": True,
            "execution_id": execution_id,
            "workflow_id": workflow_id,
            "status": "TRIGGERED",
            "triggered_at": now_ts,
        }
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, json.JSONDecodeError) as exc:
        raise HTTPException(502, f"n8n workflow trigger failed: {exc}")


# ------------------------------------------------------------------
# AWS resources - real infrastructure queries (no hardcoded ARNs)
# ------------------------------------------------------------------

@router.get("/superadmin/aws/resources", response_model=list[dict], dependencies=[Depends(require_owner)])
def superadmin_aws_resources() -> list[dict[str, Any]]:
    """AWS infrastructure resource inventory - queried from real AWS APIs."""
    resources: list[dict[str, Any]] = []
    region = os.getenv("AWS_REGION", "ap-southeast-2")

    # ECS clusters and services
    try:
        import boto3
        ecs = boto3.client("ecs", region_name=region)
        clusters = ecs.list_clusters().get("clusterArns", [])
        for cluster_arn in clusters:
            cluster_name = cluster_arn.split("/")[-1]
            resources.append({
                "resource_id": cluster_name,
                "name": f"ECS Cluster: {cluster_name}",
                "type": "AWS::ECS::Cluster",
                "region": region,
                "status": "ONLINE",
                "arn": cluster_arn,
            })
            services = ecs.list_services(cluster=cluster_arn).get("serviceArns", [])
            if services:
                svc_desc = ecs.describe_services(cluster=cluster_arn, services=services)
                for svc in svc_desc.get("services", []):
                    resources.append({
                        "resource_id": svc["serviceName"],
                        "name": f"ECS Service: {svc['serviceName']}",
                        "type": "AWS::ECS::Service",
                        "region": region,
                        "status": svc.get("status", "UNKNOWN"),
                        "arn": svc["serviceArn"],
                    })
    except Exception:
        pass

    # RDS instances
    try:
        import boto3
        rds = boto3.client("rds", region_name=region)
        instances = rds.describe_db_instances().get("DBInstances", [])
        for inst in instances:
            resources.append({
                "resource_id": inst["DBInstanceIdentifier"],
                "name": f"RDS: {inst['DBInstanceIdentifier']}",
                "type": "AWS::RDS::DBInstance",
                "region": region,
                "status": inst.get("DBInstanceStatus", "UNKNOWN"),
                "arn": inst["DBInstanceArn"],
            })
    except Exception:
        pass

    # Secrets Manager secrets
    try:
        import boto3
        sm = boto3.client("secretsmanager", region_name=region)
        secrets_list = sm.list_secrets().get("SecretList", [])
        for sec in secrets_list:
            resources.append({
                "resource_id": sec["Name"],
                "name": f"Secrets Manager: {sec['Name']}",
                "type": "AWS::SecretsManager::Secret",
                "region": region,
                "status": "ONLINE",
                "arn": sec["ARN"],
            })
    except Exception:
        pass

    if not resources:
        return [{
            "resource_id": "none",
            "name": "No AWS resources discoverable",
            "type": "None",
            "region": region,
            "status": "UNAVAILABLE",
            "arn": "",
            "reason": "AWS credentials not configured or no accessible resources",
        }]
    return resources


# ------------------------------------------------------------------
# AWS billing - real billing data (no hardcoded costs)
# ------------------------------------------------------------------

@router.get("/superadmin/aws/billing", response_model=dict, dependencies=[Depends(require_owner)])
def superadmin_aws_billing() -> dict[str, Any]:
    """AWS billing telemetry - queried from real AWS Cost Explorer."""
    now_ts = _now_ts()
    try:
        import boto3
        ce = boto3.client("ce", region_name="us-east-1")
        end = datetime.now(timezone.utc).date()
        start = __import__("datetime").date(end.year, end.month, 1)
        result = ce.get_cost_and_usage(
            TimePeriod={"Start": str(start), "End": str(end)},
            Granularity="MONTHLY",
            Metrics=["UnblendedCost"],
        )
        total = 0.0
        for period in result.get("ResultsByTime", []):
            total += float(period.get("Total", {}).get("UnblendedCost", {}).get("Amount", 0))
        return {
            "status": "QUERIED",
            "monthly_cost_usd": round(total, 2),
            "currency": "USD",
            "region": "ap-southeast-2",
            "period": f"{start} to {end}",
            "last_updated": now_ts,
            "source": "AWS Cost Explorer",
        }
    except Exception:
        return {
            "status": "NOT_CONFIGURED",
            "monthly_cost_usd": None,
            "currency": None,
            "region": "ap-southeast-2",
            "last_updated": now_ts,
            "reason": "AWS Cost Explorer not accessible or credentials not configured",
        }


# ------------------------------------------------------------------
# API telemetry - real route inventory, no hardcoded latency
# ------------------------------------------------------------------

@router.get("/superadmin/api-telemetry", response_model=dict, dependencies=[Depends(require_owner)])
def superadmin_api_telemetry(request: Request) -> dict[str, Any]:
    """Return real FastAPI route inventory from the running application."""
    endpoints = []
    category_counts: dict[str, int] = defaultdict(int)

    for route in request.app.routes:
        path = getattr(route, "path", None)
        methods = sorted(getattr(route, "methods", set()) or [])
        clean_methods = [m for m in methods if m not in {"HEAD", "OPTIONS"}]
        if path and path.startswith("/api") and clean_methods:
            cat = "General API"
            if "/checkout" in path:
                cat = "Live Checkout"
            elif "/email-observer" in path:
                cat = "Email Observer"
            elif "/android" in path or "/devices" in path:
                cat = "Cloud Android Fleet"
            elif "/merchant" in path or "/onboarding" in path:
                cat = "Merchant Workspace"
            elif "/n8n" in path or "/workflow" in path:
                cat = "Workflow Engine"
            elif "/aws" in path or "/system" in path:
                cat = "Cloud Infrastructure"
            elif "/superadmin" in path or "/owner" in path:
                cat = "Super Admin Core"
            elif "/dacp" in path:
                cat = "Adapter Control Plane"

            category_counts[cat] += 1
            endpoints.append({
                "path": path,
                "methods": clean_methods,
                "name": getattr(route, "name", "").replace("_", " ").title(),
                "category": cat,
            })

    endpoints.sort(key=lambda e: (e["category"], e["path"]))
    return {
        "service": "DISHA 8.2 Agentic Backend",
        "endpoint_count": len(endpoints),
        "endpoints": endpoints,
        "category_counts": dict(category_counts),
        "generated_at": _now_ts(),
    }


# ------------------------------------------------------------------
# UPI intelligence - derived from real DB records
# ------------------------------------------------------------------

def _build_upi_intel_payload(conn, merchant_filter: str | None) -> dict[str, Any]:
    now_ts = _now_ts()
    today_start = now_ts - (now_ts % 86400)

    acc_stmt = select(accounts)
    health_stmt = select(upi_health)
    worker_stmt = select(workers)
    rot_stmt = select(upi_rotation_log).order_by(upi_rotation_log.c.created.desc()).limit(50)
    ord_stmt = select(orders)
    ce_stmt = select(credit_events).where(credit_events.c.observation_direction == "CREDIT")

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

    account_ids = [a["id"] for a in acc_rows]
    observed_by_reference = {}
    # Bank evidence takes precedence when a device reports the same credit.
    for table, reference, amount in (
        (daace_bank_evidence, daace_bank_evidence.c.rrn, daace_bank_evidence.c.amount_paise),
        (email_test_observations, email_test_observations.c.reference, email_test_observations.c.amount_minor),
        (email_unassigned_credits, email_unassigned_credits.c.reference, email_unassigned_credits.c.amount_minor),
    ):
        rows = conn.execute(select(table.c.account_id, reference, amount).where(
            table.c.account_id.in_(account_ids), reference.is_not(None),
        ))
        for account_id, rrn, paise in rows:
            observed_by_reference.setdefault((account_id, rrn), int(paise))
    observed_without_reference = 0
    for credit in ce_rows:
        reference = credit["transaction_reference"]
        if reference:
            observed_by_reference.setdefault((credit["receiving_account_id"], reference), int(credit["amount_paise"]))
        else:
            observed_without_reference += int(credit["amount_paise"])
    observed_paise = observed_without_reference + sum(observed_by_reference.values())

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


# ------------------------------------------------------------------
# Account validation - unchanged, uses real validation
# ------------------------------------------------------------------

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


# ------------------------------------------------------------------
# Retired synthetic payment routes
# ------------------------------------------------------------------

@router.post("/public/live-one-rupee-checkout")
@router.post("/api/public/live-one-rupee-checkout")
def retired_test_entry():
    raise HTTPException(410, "Use /agenticcheckouttest")


@router.get("/checkout/live-status/{checkout_id}")
@router.get("/api/checkout/live-status/{checkout_id}")
@router.post("/checkout/submit-utr/{checkout_id}")
@router.post("/api/checkout/submit-utr/{checkout_id}")
def retired_simulation(checkout_id: str):
    raise HTTPException(410, "Synthetic payment verification retired")


@router.get("/android/telemetry", response_model=dict)
@router.get("/api/android/telemetry", response_model=dict)
def get_android_telemetry(request: Request) -> dict[str, Any]:
    """Returns authentic Android telemetry from the bridge."""
    require_owner(request, request.headers.get("authorization"))
    return android_bridge.get_telemetry()


@router.get("/android/live-screen")
@router.get("/api/android/live-screen")
def get_android_live_screen(request: Request):
    """Streams the live Android frame from the bridge."""
    require_owner(request, request.headers.get("authorization"))
    img_bytes = android_bridge.capture_screenshot()
    if img_bytes:
        from fastapi import Response
        return Response(content=img_bytes, media_type="image/png")
    from fastapi import Response
    return Response(status_code=204)


@router.get("/android/stream-status")
@router.get("/api/android/stream-status")
def get_android_stream_status(request: Request):
    """Returns active live stream configuration and ADB status."""
    require_owner(request, request.headers.get("authorization"))
    stream_url = os.getenv("ANDROID_STREAM_URL", "https://stream.disha8-2.thenitishkr.in")
    connected = android_bridge.ensure_connected()
    return {
        "connected": connected,
        "adb_endpoint": f"{android_bridge.host}:{android_bridge.port}",
        "device_id": android_bridge.device_id,
        "stream_url": stream_url,
        "stream_ready": connected,
        "interactive_supported": connected,
    }


@router.post("/android/tap")
@router.post("/api/android/tap")
def android_send_tap(request: Request, body: dict):
    """Sends tap event to Android screen at (x, y)."""
    require_owner(request, request.headers.get("authorization"))
    x = int(body.get("x", 540))
    y = int(body.get("y", 1200))
    success = android_bridge.send_tap(x, y)
    return {"success": success, "x": x, "y": y}


@router.post("/android/swipe")
@router.post("/api/android/swipe")
def android_send_swipe(request: Request, body: dict):
    """Sends swipe event from (x1, y1) to (x2, y2)."""
    require_owner(request, request.headers.get("authorization"))
    x1 = int(body.get("x1", 540))
    y1 = int(body.get("y1", 1600))
    x2 = int(body.get("x2", 540))
    y2 = int(body.get("y2", 600))
    duration = int(body.get("duration", 300))
    success = android_bridge.send_swipe(x1, y1, x2, y2, duration)
    return {"success": success, "from": [x1, y1], "to": [x2, y2]}


@router.post("/android/key")
@router.post("/api/android/key")
def android_send_key(request: Request, body: dict):
    """Sends Android keycode (4=BACK, 3=HOME, 187=RECENTS)."""
    require_owner(request, request.headers.get("authorization"))
    keycode = int(body.get("keycode", 3))
    success = android_bridge.send_key(keycode)
    return {"success": success, "keycode": keycode}


@router.post("/android/text")
@router.post("/api/android/text")
def android_send_text(request: Request, body: dict):
    """Sends text string to active focused field on Android."""
    require_owner(request, request.headers.get("authorization"))
    text_val = str(body.get("text", "")).strip()
    success = android_bridge.send_text(text_val)
    return {"success": success, "text": text_val}


@router.post("/android/launch-app")
@router.post("/api/android/launch-app")
def android_launch_app(request: Request, body: dict):
    """Launches app by package name."""
    require_owner(request, request.headers.get("authorization"))
    pkg = str(body.get("package", "")).strip()
    success = android_bridge.launch_app(pkg)
    return {"success": success, "package": pkg}
