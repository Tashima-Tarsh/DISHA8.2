"""DACP API routes — Adapter Control Plane HTTP endpoints.

All endpoints require owner authentication. DACP exposes adapter registry,
health, agent, execution job, receipt, observation provenance and audit
endpoints. No adapter may declare financial settlement through these routes.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from checkout.agentic_api import Merchant, merchant_id, require_owner
from checkout.agentic_storage import (
    dacp_agent_registry,
    dacp_agent_capabilities,
    dacp_execution_jobs,
    dacp_execution_receipts,
    dacp_integration_audit_events,
    dacp_observation_provenance,
    merchants,
    orders,
)
from checkout.dacp import (
    DACP,
    AdapterConfig,
    DACPError,
    AdapterNotConnected,
    AdapterNotFound,
)

router = APIRouter(prefix="/api/dacp", tags=["dacp"])


def _dacp(request: Request) -> DACP:
    dacp = getattr(request.app.state, "dacp", None)
    if dacp is None:
        raise HTTPException(503, "DACP not initialized")
    return dacp


# ------------------------------------------------------------------
# Request / response models
# ------------------------------------------------------------------

class AdapterRegisterInput(BaseModel):
    adapter_name: str = Field(pattern=r"^(paperclip|openclaw|mobilerun|agency_agents|hermes_agent|open_autoglm)$")
    display_name: str = Field(min_length=1, max_length=150)
    framework: str = Field(min_length=1, max_length=64)
    purpose: str = Field(min_length=1)
    upstream_url: Optional[str] = Field(default=None, max_length=512)
    pinned_sha: Optional[str] = Field(default=None, max_length=64)
    boundary_mode: str = Field(default="Pinned Adapter", max_length=128)
    license_reviewed: bool = False


class AdapterConfigureInput(BaseModel):
    adapter_name: str = Field(pattern=r"^(paperclip|openclaw|mobilerun|agency_agents|hermes_agent|open_autoglm)$")
    api_base_url: str = Field(min_length=1, max_length=512)
    api_key: Optional[str] = Field(default=None, max_length=1024)
    auth_mode: str = Field(default="BEARER", pattern=r"^(BEARER|API_KEY|NONE)$")
    enabled: bool = True


class AdapterStateInput(BaseModel):
    adapter_name: str = Field(pattern=r"^(paperclip|openclaw|mobilerun|agency_agents|hermes_agent|open_autoglm)$")


class AdapterEnableInput(BaseModel):
    adapter_name: str = Field(pattern=r"^(paperclip|openclaw|mobilerun|agency_agents|hermes_agent|open_autoglm)$")


class AdapterDisableInput(BaseModel):
    adapter_name: str = Field(pattern=r"^(paperclip|openclaw|mobilerun|agency_agents|hermes_agent|open_autoglm)$")
    reason: str = Field(min_length=1, max_length=500)


class AdapterRevokeInput(BaseModel):
    adapter_name: str = Field(pattern=r"^(paperclip|openclaw|mobilerun|agency_agents|hermes_agent|open_autoglm)$")


class AgentRegisterInput(BaseModel):
    agent_id: str = Field(min_length=1, max_length=128)
    adapter_name: str = Field(pattern=r"^(paperclip|openclaw|mobilerun|agency_agents|hermes_agent|open_autoglm)$")
    upstream_agent_id: Optional[str] = Field(default=None, max_length=128)
    display_name: Optional[str] = Field(default=None, max_length=150)
    tenant_id: Optional[str] = Field(default=None, max_length=32)
    capabilities: list[str] = Field(default_factory=list)


class AgentHeartbeatInput(BaseModel):
    agent_id: str = Field(min_length=1, max_length=128)
    heartbeat_ts: Optional[int] = Field(default=None, ge=0)


class ExecutionJobInput(BaseModel):
    adapter_name: str = Field(pattern=r"^(paperclip|openclaw|mobilerun|agency_agents|hermes_agent|open_autoglm)$")
    task_type: str = Field(min_length=1, max_length=64)
    task_payload: Optional[dict] = Field(default=None)
    agent_id: Optional[str] = Field(default=None, max_length=128)
    merchant_id: Optional[str] = Field(default=None, max_length=32)


class ObservationInput(BaseModel):
    adapter_name: str = Field(pattern=r"^(paperclip|openclaw|mobilerun|agency_agents|hermes_agent|open_autoglm)$")
    source_type: str = Field(min_length=1, max_length=64)
    source_id: str = Field(min_length=1, max_length=128)
    order_id: Optional[str] = Field(default=None, max_length=48)
    merchant_id: Optional[str] = Field(default=None, max_length=32)
    amount_paise: Optional[int] = Field(default=None, ge=100)
    transaction_reference: Optional[str] = Field(default=None, max_length=128)
    evidence_digest: str = Field(min_length=1, max_length=128)


# ------------------------------------------------------------------
# Adapter registry endpoints
# ------------------------------------------------------------------

@router.post("/adapters/register", status_code=201)
def register_adapter(request: Request, body: AdapterRegisterInput):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.begin() as conn:
        result = dacp.register_adapter(
            conn,
            adapter_name=body.adapter_name,
            display_name=body.display_name,
            framework=body.framework,
            purpose=body.purpose,
            upstream_url=body.upstream_url,
            pinned_sha=body.pinned_sha,
            boundary_mode=body.boundary_mode,
            license_reviewed=body.license_reviewed,
        )
    return result


@router.post("/adapters/configure")
def configure_adapter(request: Request, body: AdapterConfigureInput):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    config = AdapterConfig(
        adapter_name=body.adapter_name,
        api_base_url=body.api_base_url,
        api_key=body.api_key,
        auth_mode=body.auth_mode,
        enabled=body.enabled,
    )
    with request.app.state.engine.begin() as conn:
        result = dacp.configure_adapter(conn, adapter_name=body.adapter_name, config=config)
    return result


@router.post("/adapters/enable")
def enable_adapter(request: Request, body: AdapterEnableInput):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.begin() as conn:
        result = dacp.enable_adapter(conn, adapter_name=body.adapter_name)
    return result


@router.post("/adapters/disable")
def disable_adapter(request: Request, body: AdapterDisableInput):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.begin() as conn:
        result = dacp.disable_adapter(conn, adapter_name=body.adapter_name, reason=body.reason)
    return result


@router.post("/adapters/revoke")
def revoke_adapter(request: Request, body: AdapterRevokeInput):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.begin() as conn:
        result = dacp.revoke_adapter(conn, adapter_name=body.adapter_name)
    return result


@router.get("/adapters")
def list_adapters(request: Request):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.connect() as conn:
        adapters = dacp.list_adapters(conn)
    return {
        "adapters": adapters,
        "total": len(adapters),
        "connected": sum(1 for a in adapters if a["state"] == "CONNECTED"),
        "disabled": sum(1 for a in adapters if a["state"] == "DISABLED"),
        "not_configured": sum(1 for a in adapters if a["state"] == "NOT_CONFIGURED"),
        "generated_at": int(time.time()),
    }


@router.get("/adapters/{adapter_name}")
def get_adapter(request: Request, adapter_name: str):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.connect() as conn:
        row = dacp.get_adapter(conn, adapter_name=adapter_name)
    if row is None:
        raise HTTPException(404, "Adapter not found")
    return row


@router.get("/adapters/{adapter_name}/validate")
def validate_adapter(request: Request, adapter_name: str):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.connect() as conn:
        return dacp.validate_adapter_state(conn, adapter_name=adapter_name)


# ------------------------------------------------------------------
# Health endpoints
# ------------------------------------------------------------------

@router.post("/adapters/{adapter_name}/health")
async def record_health(request: Request, adapter_name: str):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    # Perform a genuine upstream probe; never accept caller-controlled state.
    with request.app.state.engine.begin() as conn:
        result = dacp.upstream_probe(conn, adapter_name=adapter_name)
        return dacp.record_health(conn, result=result)


@router.get("/adapters/{adapter_name}/health-history")
def get_health_history(request: Request, adapter_name: str, limit: int = 50):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.connect() as conn:
        history = dacp.get_health_history(conn, adapter_name=adapter_name, limit=limit)
    return {
        "adapter_name": adapter_name,
        "history": history,
    }


# ------------------------------------------------------------------
# Agent endpoints
# ------------------------------------------------------------------

@router.post("/agents/register", status_code=201)
def register_agent(request: Request, body: AgentRegisterInput):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.begin() as conn:
        return dacp.register_agent(
            conn,
            agent_id=body.agent_id,
            adapter_name=body.adapter_name,
            upstream_agent_id=body.upstream_agent_id,
            display_name=body.display_name,
            tenant_id=body.tenant_id,
            capabilities=body.capabilities,
        )


@router.post("/agents/heartbeat")
def agent_heartbeat(request: Request, body: AgentHeartbeatInput):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.begin() as conn:
        return dacp.record_agent_heartbeat(conn, agent_id=body.agent_id, heartbeat_ts=body.heartbeat_ts)


@router.get("/agents")
def list_agents(request: Request, adapter_name: Optional[str] = None):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.connect() as conn:
        agents = dacp.list_agents(conn, adapter_name=adapter_name)
    return {
        "agents": agents,
        "total": len(agents),
    }


# ------------------------------------------------------------------
# Execution job endpoints
# ------------------------------------------------------------------

@router.post("/execution/jobs", status_code=201)
def create_execution_job(request: Request, body: ExecutionJobInput):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.begin() as conn:
        return dacp.create_execution_job(
            conn,
            adapter_name=body.adapter_name,
            task_type=body.task_type,
            task_payload=body.task_payload,
            agent_id=body.agent_id,
            merchant_id=body.merchant_id,
        )


@router.get("/execution/jobs/{job_id}")
def get_execution_job(request: Request, job_id: str):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.connect() as conn:
        row = dacp.get_execution_job(conn, job_id=job_id)
    if row is None:
        raise HTTPException(404, "Execution job not found")
    return row


@router.get("/execution/jobs")
def list_execution_jobs(request: Request, adapter_name: Optional[str] = None, status: Optional[str] = None):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.connect() as conn:
        jobs = dacp.list_execution_jobs(conn, adapter_name=adapter_name, status=status)
    return {
        "jobs": jobs,
        "total": len(jobs),
    }


@router.post("/execution/jobs/{job_id}/update")
async def update_execution_job(request: Request, job_id: str):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    body = await _read_json(request)
    with request.app.state.engine.begin() as conn:
        return dacp.update_execution_job(
            conn,
            job_id=job_id,
            status=body.get("status", "PENDING"),
            result=body.get("result"),
            error_message=body.get("error_message"),
            attempts=body.get("attempts"),
            completed=bool(body.get("completed", False)),
        )


@router.post("/execution/receipts", status_code=201)
async def record_execution_receipt(request: Request):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    body = await _read_json(request)
    with request.app.state.engine.begin() as conn:
        return dacp.record_execution_receipt(
            conn,
            job_id=body["job_id"],
            adapter_name=body["adapter_name"],
            task_type=body["task_type"],
            receipt_payload=body["receipt_payload"],
        )


# ------------------------------------------------------------------
# Observation provenance endpoints
# ------------------------------------------------------------------

@router.post("/observations/provenance", status_code=201)
def record_observation_provenance(request: Request, body: ObservationInput):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.begin() as conn:
        return dacp.record_observation_provenance(
            conn,
            adapter_name=body.adapter_name,
            source_type=body.source_type,
            source_id=body.source_id,
            order_id=body.order_id,
            merchant_id=body.merchant_id,
            amount_paise=body.amount_paise,
            transaction_reference=body.transaction_reference,
            evidence_digest=body.evidence_digest,
        )


@router.post("/observations/{provenance_id}/consume")
def mark_observation_consumed(request: Request, provenance_id: str):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.begin() as conn:
        return dacp.mark_observation_consumed(conn, provenance_id=provenance_id)


# ------------------------------------------------------------------
# Audit endpoints
# ------------------------------------------------------------------

@router.get("/audit/events")
def list_audit_events(request: Request, adapter_name: Optional[str] = None, limit: int = 100):
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.connect() as conn:
        events = dacp.list_audit_events(conn, adapter_name=adapter_name, limit=limit)
    return {
        "events": events,
        "total": len(events),
    }


# ------------------------------------------------------------------
# Merchant-scoped DACP endpoints (tenant-isolated)
# ------------------------------------------------------------------

@router.get("/merchant/adapters")
def merchant_adapters(request: Request, merchant: Merchant):
    """List adapters visible to the merchant's tenant.

    Only returns adapters that are configured and reachable. Never exposes
    platform owner tokens or credentials.
    """
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.connect() as conn:
        # Join agents -> tenant to filter by merchant
        all_adapters = dacp.list_adapters(conn)
        # Get merchant's agents
        agent_rows = conn.execute(
            select(dacp_agent_registry.c.adapter_name).where(
                dacp_agent_registry.c.tenant_id == merchant
            ).distinct()
        ).mappings().all()
        merchant_adapter_names = {row["adapter_name"] for row in agent_rows}
        adapters = [
            a for a in all_adapters
            if a["adapter_name"] in merchant_adapter_names
            and a["configured"]
            and a["state"] in ("CONNECTED", "DEGRADED")
        ]
    return {
        "adapters": adapters,
        "total": len(adapters),
        "connected": sum(1 for a in adapters if a["state"] == "CONNECTED"),
        "merchant_id": merchant,
    }


@router.get("/merchant/agents")
def merchant_agents(request: Request, merchant: Merchant):
    """List agents belonging to the merchant's tenant."""
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.connect() as conn:
        rows = conn.execute(
            select(dacp_agent_registry).where(
                dacp_agent_registry.c.tenant_id == merchant
            ).order_by(dacp_agent_registry.c.agent_id)
        ).mappings().all()
    return {
        "agents": [dict(row) for row in rows],
        "total": len(rows),
        "merchant_id": merchant,
    }


@router.get("/merchant/execution/jobs")
def merchant_execution_jobs(request: Request, merchant: Merchant, status: Optional[str] = None):
    """List execution jobs for the merchant's tenant.

    Joins through agents to filter by tenant_id.
    """
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.connect() as conn:
        stmt = select(dacp_execution_jobs).join(
            dacp_agent_registry,
            dacp_execution_jobs.c.agent_id == dacp_agent_registry.c.agent_id,
            isouter=True,
        ).where(
            dacp_agent_registry.c.tenant_id == merchant
        )
        if status is not None:
            stmt = stmt.where(dacp_execution_jobs.c.status == status)
        rows = conn.execute(stmt.order_by(dacp_execution_jobs.c.created_at.desc())).mappings().all()
    return {
        "jobs": [dict(row) for row in rows],
        "total": len(rows),
        "merchant_id": merchant,
    }


@router.get("/merchant/observations/provenance")
def merchant_observations(request: Request, merchant: Merchant, limit: int = 100):
    """List observation provenance for the merchant's tenant.

    Joins through orders to filter by merchant_id.
    """
    require_owner(request, request.headers.get("authorization"))
    dacp = _dacp(request)
    with request.app.state.engine.connect() as conn:
        rows = conn.execute(
            select(dacp_observation_provenance).join(
                orders,
                dacp_observation_provenance.c.order_id == orders.c.id,
                isouter=True,
            ).where(
                orders.c.merchant_id == merchant
            ).order_by(
                dacp_observation_provenance.c.received_at.desc()
            ).limit(limit)
        ).mappings().all()
    return {
        "observations": [dict(row) for row in rows],
        "total": len(rows),
        "merchant_id": merchant,
    }


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

async def _read_json(request: Request) -> dict[str, Any]:
    body = await request.body()
    if not body:
        return {}
    try:
        return json.loads(body)
    except Exception:
        raise HTTPException(422, "Invalid JSON body")
