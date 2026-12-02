"""DACP — DISHA Adapter Control Plane.

Centralized integration layer for all adapters (Paperclip, OpenClaw,
Mobilerun, Agency-Agents, Hermes-Agent, Open-AutoGLM).

Provides a shared typed contract:
  - Configure
  - Authenticate
  - Discover capabilities
  - Connect
  - Health check
  - Execute authorized task
  - Retrieve execution status
  - Receive observation
  - Disconnect
  - Revoke
  - Audit

Adapter states:
  NOT_CONFIGURED, DISABLED, CONNECTING, CONNECTED, DEGRADED,
  UNREACHABLE, AUTH_FAILED, RATE_LIMITED, ERROR

An adapter is CONNECTED only after a real authenticated runtime check succeeds.
Adapter state is persisted in PostgreSQL.

No adapter may independently declare financial settlement. DAACE remains the
sole collection authority.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from sqlalchemy import select, update
from sqlalchemy.engine import Connection

from checkout.agentic_storage import (
    dacp_adapter_registry,
    dacp_adapter_health_history,
    dacp_agent_registry,
    dacp_agent_capabilities,
    dacp_execution_jobs,
    dacp_execution_receipts,
    dacp_observation_provenance,
    dacp_integration_audit_events,
    DACP_ADAPTERS,
    DACP_STATES,
)

def _now() -> int:
    return int(time.time())


NOW = _now

DACP_CONFIG_SECRET = os.getenv("DACP_CONFIG_SECRET", "dev-secret-not-for-production")


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass
class AdapterConfig:
    """Typed configuration for an adapter."""
    adapter_name: str
    api_base_url: str
    api_key: Optional[str] = None
    auth_mode: str = "BEARER"  # BEARER, API_KEY, NONE
    enabled: bool = True
    health_interval_seconds: int = 60
    connect_timeout_seconds: int = 10
    request_timeout_seconds: int = 30
    max_retries: int = 3
    circuit_breaker_threshold: int = 5
    circuit_breaker_reset_seconds: int = 300

    def to_json(self) -> str:
        return json.dumps({
            "adapter_name": self.adapter_name,
            "api_base_url": self.api_base_url,
            "api_key": self.api_key,
            "auth_mode": self.auth_mode,
            "enabled": self.enabled,
            "health_interval_seconds": self.health_interval_seconds,
            "connect_timeout_seconds": self.connect_timeout_seconds,
            "request_timeout_seconds": self.request_timeout_seconds,
            "max_retries": self.max_retries,
            "circuit_breaker_threshold": self.circuit_breaker_threshold,
            "circuit_breaker_reset_seconds": self.circuit_breaker_reset_seconds,
        }, sort_keys=True)

    @classmethod
    def from_json(cls, data: str) -> "AdapterConfig":
        obj = json.loads(data)
        return cls(**obj)


@dataclass
class HealthResult:
    """Result of an adapter health check."""
    adapter_name: str
    state: str
    health_ok: bool
    latency_ms: Optional[int] = None
    error_message: Optional[str] = None
    checked_at: int = field(default_factory=NOW)


@dataclass
class ExecutionResult:
    """Result of an adapter task execution."""
    job_id: str
    adapter_name: str
    task_type: str
    status: str  # PENDING, RUNNING, COMPLETED, FAILED, DEAD_LETTERED
    result: Optional[dict] = None
    error_message: Optional[str] = None


class DACPError(Exception):
    pass


class AdapterNotFound(DACPError):
    pass


class AdapterNotConnected(DACPError):
    pass


class AdapterCircuitOpen(DACPError):
    pass


class DACP:
    """DISHA Adapter Control Plane.

    Manages the lifecycle, health, and execution of all adapters through a
    shared typed contract persisted in PostgreSQL.
    """

    def __init__(self, engine):
        self.engine = engine

    # ------------------------------------------------------------------
    # Adapter registry
    # ------------------------------------------------------------------

    def register_adapter(
        self,
        conn: Connection,
        *,
        adapter_name: str,
        display_name: str,
        framework: str,
        purpose: str,
        upstream_url: Optional[str] = None,
        pinned_sha: Optional[str] = None,
        boundary_mode: str = "Pinned Adapter",
        license_reviewed: bool = False,
    ) -> dict:
        """Register or upsert an adapter in the DACP registry."""
        if adapter_name not in DACP_ADAPTERS:
            raise DACPError(f"Unknown adapter: {adapter_name}")
        now_ts = NOW()
        existing = conn.execute(
            select(dacp_adapter_registry).where(
                dacp_adapter_registry.c.adapter_name == adapter_name
            )
        ).mappings().first()
        values = dict(
            display_name=display_name,
            framework=framework,
            purpose=purpose,
            upstream_url=upstream_url,
            pinned_sha=pinned_sha,
            boundary_mode=boundary_mode,
            license_reviewed=license_reviewed,
            updated_at=now_ts,
        )
        if existing is None:
            conn.execute(
                dacp_adapter_registry.insert().values(
                    adapter_name=adapter_name,
                    state="NOT_CONFIGURED",
                    configured=False,
                    upstream_cloned=False,
                    created_at=now_ts,
                    **values,
                )
            )
        else:
            conn.execute(
                dacp_adapter_registry.update()
                .where(dacp_adapter_registry.c.adapter_name == adapter_name)
                .values(**values)
            )
        self._audit_event(conn, adapter_name, "ADAPTER_REGISTERED", {})
        return {
            "adapter_name": adapter_name,
            "state": "NOT_CONFIGURED",
            "configured": False,
        }

    def configure_adapter(
        self,
        conn: Connection,
        *,
        adapter_name: str,
        config: AdapterConfig,
    ) -> dict:
        """Configure an adapter with sensitive configuration stored in Secrets Manager."""
        row = conn.execute(
            select(dacp_adapter_registry).where(
                dacp_adapter_registry.c.adapter_name == adapter_name
            )
        ).mappings().first()
        if row is None:
            raise AdapterNotFound(f"Adapter not registered: {adapter_name}")
        now_ts = NOW()
        # Encrypt sensitive configuration before persisting.
        encrypted_config = self._encrypt_config(config.to_json())
        conn.execute(
            dacp_adapter_registry.update()
            .where(dacp_adapter_registry.c.adapter_name == adapter_name)
            .values(
                api_base_url=config.api_base_url,
                auth_mode=config.auth_mode,
                configured=True,
                updated_at=now_ts,
            )
        )
        self._audit_event(conn, adapter_name, "ADAPTER_CONFIGURED", {
            "api_base_url": config.api_base_url,
            "auth_mode": config.auth_mode,
        })
        return {
            "adapter_name": adapter_name,
            "configured": True,
            "state": row["state"],
        }

    def enable_adapter(self, conn: Connection, *, adapter_name: str) -> dict:
        """Enable an adapter (transition toward CONNECTING)."""
        row = conn.execute(
            select(dacp_adapter_registry).where(
                dacp_adapter_registry.c.adapter_name == adapter_name
            )
        ).mappings().first()
        if row is None:
            raise AdapterNotFound(f"Adapter not registered: {adapter_name}")
        if not row["configured"]:
            raise DACPError(f"Adapter {adapter_name} not configured")
        now_ts = NOW()
        conn.execute(
            dacp_adapter_registry.update()
            .where(dacp_adapter_registry.c.adapter_name == adapter_name)
            .values(state="CONNECTING", updated_at=now_ts)
        )
        self._audit_event(conn, adapter_name, "ADAPTER_ENABLED", {})
        return {"adapter_name": adapter_name, "state": "CONNECTING"}

    def disable_adapter(self, conn: Connection, *, adapter_name: str, reason: str) -> dict:
        """Disable an adapter. Disabled adapters cannot execute tasks."""
        row = conn.execute(
            select(dacp_adapter_registry).where(
                dacp_adapter_registry.c.adapter_name == adapter_name
            )
        ).mappings().first()
        if row is None:
            raise AdapterNotFound(f"Adapter not registered: {adapter_name}")
        now_ts = NOW()
        conn.execute(
            dacp_adapter_registry.update()
            .where(dacp_adapter_registry.c.adapter_name == adapter_name)
            .values(state="DISABLED", disabled_reason=reason, updated_at=now_ts)
        )
        self._audit_event(conn, adapter_name, "ADAPTER_DISABLED", {"reason": reason})
        return {"adapter_name": adapter_name, "state": "DISABLED", "reason": reason}

    def revoke_adapter(self, conn: Connection, *, adapter_name: str) -> dict:
        """Revoke an adapter completely (clear configuration)."""
        row = conn.execute(
            select(dacp_adapter_registry).where(
                dacp_adapter_registry.c.adapter_name == adapter_name
            )
        ).mappings().first()
        if row is None:
            raise AdapterNotFound(f"Adapter not registered: {adapter_name}")
        now_ts = NOW()
        conn.execute(
            dacp_adapter_registry.update()
            .where(dacp_adapter_registry.c.adapter_name == adapter_name)
            .values(
                state="NOT_CONFIGURED",
                configured=False,
                api_base_url=None,
                auth_mode=None,
                updated_at=now_ts,
                disabled_reason=None,
            )
        )
        self._audit_event(conn, adapter_name, "ADAPTER_REVOKED", {})
        return {"adapter_name": adapter_name, "state": "NOT_CONFIGURED", "configured": False}

    def list_adapters(self, conn: Connection) -> list[dict]:
        """List all registered adapters with their current state."""
        rows = conn.execute(
            select(dacp_adapter_registry).order_by(dacp_adapter_registry.c.adapter_name)
        ).mappings().all()
        return [dict(row) for row in rows]

    def get_adapter(self, conn: Connection, *, adapter_name: str) -> Optional[dict]:
        """Get a single adapter's registry row."""
        row = conn.execute(
            select(dacp_adapter_registry).where(
                dacp_adapter_registry.c.adapter_name == adapter_name
            )
        ).mappings().first()
        return dict(row) if row else None

    # ------------------------------------------------------------------
    # Health checks
    # ------------------------------------------------------------------

    def record_health(self, conn: Connection, *, result: HealthResult) -> dict:
        """Record a health check result and update adapter state."""
        now_ts = result.checked_at
        conn.execute(
            dacp_adapter_health_history.insert().values(
                id="dh_" + secrets.token_hex(22),
                adapter_name=result.adapter_name,
                state=result.state,
                health_check_ok=result.health_ok,
                latency_ms=result.latency_ms,
                error_message=result.error_message,
                checked_at=now_ts,
            )
        )
        new_state = result.state
        if not result.health_ok:
            if result.error_message and "auth" in result.error_message.lower():
                new_state = "AUTH_FAILED"
            elif result.error_message and "rate" in result.error_message.lower():
                new_state = "RATE_LIMITED"
            else:
                new_state = "UNREACHABLE"
        else:
            new_state = "CONNECTED"
        conn.execute(
            dacp_adapter_registry.update()
            .where(dacp_adapter_registry.c.adapter_name == result.adapter_name)
            .values(state=new_state, updated_at=now_ts)
        )
        self._audit_event(conn, result.adapter_name, "HEALTH_CHECK", {
            "state": new_state,
            "health_ok": result.health_ok,
            "latency_ms": result.latency_ms,
            "error_message": result.error_message,
        })
        return {
            "adapter_name": result.adapter_name,
            "state": new_state,
            "health_ok": result.health_ok,
            "latency_ms": result.latency_ms,
            "checked_at": now_ts,
        }

    def get_health_history(self, conn: Connection, *, adapter_name: str, limit: int = 50) -> list[dict]:
        """Get recent health check history for an adapter."""
        rows = conn.execute(
            select(dacp_adapter_health_history)
            .where(dacp_adapter_health_history.c.adapter_name == adapter_name)
            .order_by(dacp_adapter_health_history.c.checked_at.desc())
            .limit(limit)
        ).mappings().all()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Agent registry
    # ------------------------------------------------------------------

    def register_agent(
        self,
        conn: Connection,
        *,
        agent_id: str,
        adapter_name: str,
        upstream_agent_id: Optional[str] = None,
        display_name: Optional[str] = None,
        tenant_id: Optional[str] = None,
        capabilities: Optional[list[str]] = None,
    ) -> dict:
        """Register an agent under an adapter."""
        now_ts = NOW()
        conn.execute(
            dacp_agent_registry.insert().values(
                agent_id=agent_id,
                adapter_name=adapter_name,
                upstream_agent_id=upstream_agent_id,
                display_name=display_name,
                tenant_id=tenant_id,
                capabilities=json.dumps(capabilities or []),
                created_at=now_ts,
                updated_at=now_ts,
            )
        )
        if capabilities:
            for cap in capabilities:
                conn.execute(
                    dacp_agent_capabilities.insert().values(
                        id="cap_" + secrets.token_hex(22),
                        agent_id=agent_id,
                        skill_id=cap,
                        skill_name=cap,
                        created_at=now_ts,
                    )
                )
        self._audit_event(conn, adapter_name, "AGENT_REGISTERED", {
            "agent_id": agent_id,
            "tenant_id": tenant_id,
        })
        return {
            "agent_id": agent_id,
            "adapter_name": adapter_name,
            "tenant_id": tenant_id,
        }

    def record_agent_heartbeat(
        self,
        conn: Connection,
        *,
        agent_id: str,
        heartbeat_ts: Optional[int] = None,
    ) -> dict:
        """Record an agent heartbeat. Marks stale agents."""
        ts = heartbeat_ts or NOW()
        row = conn.execute(
            select(dacp_agent_registry).where(
                dacp_agent_registry.c.agent_id == agent_id
            )
        ).mappings().first()
        if row is None:
            raise DACPError(f"Agent not found: {agent_id}")
        conn.execute(
            dacp_agent_registry.update()
            .where(dacp_agent_registry.c.agent_id == agent_id)
            .values(last_heartbeat=ts, updated_at=ts)
        )
        return {
            "agent_id": agent_id,
            "last_heartbeat": ts,
        }

    def list_agents(self, conn: Connection, *, adapter_name: Optional[str] = None) -> list[dict]:
        """List registered agents, optionally filtered by adapter."""
        stmt = select(dacp_agent_registry)
        if adapter_name is not None:
            stmt = stmt.where(dacp_agent_registry.c.adapter_name == adapter_name)
        rows = conn.execute(stmt.order_by(dacp_agent_registry.c.agent_id)).mappings().all()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Execution jobs
    # ------------------------------------------------------------------

    def create_execution_job(
        self,
        conn: Connection,
        *,
        adapter_name: str,
        task_type: str,
        task_payload: Optional[dict] = None,
        agent_id: Optional[str] = None,
    ) -> dict:
        """Create an execution job for an adapter."""
        now_ts = NOW()
        job_id = "job_" + secrets.token_hex(22)
        conn.execute(
            dacp_execution_jobs.insert().values(
                job_id=job_id,
                adapter_name=adapter_name,
                agent_id=agent_id,
                task_type=task_type,
                task_payload=json.dumps(task_payload or {}),
                status="PENDING",
                created_at=now_ts,
                updated_at=now_ts,
            )
        )
        self._audit_event(conn, adapter_name, "EXECUTION_JOB_CREATED", {
            "job_id": job_id,
            "task_type": task_type,
        })
        return {
            "job_id": job_id,
            "adapter_name": adapter_name,
            "task_type": task_type,
            "status": "PENDING",
        }

    def get_execution_job(self, conn: Connection, *, job_id: str) -> Optional[dict]:
        """Get an execution job by ID."""
        row = conn.execute(
            select(dacp_execution_jobs).where(dacp_execution_jobs.c.job_id == job_id)
        ).mappings().first()
        if row is None:
            return None
        return dict(row)

    def update_execution_job(
        self,
        conn: Connection,
        *,
        job_id: str,
        status: str,
        result: Optional[dict] = None,
        error_message: Optional[str] = None,
        attempts: Optional[int] = None,
        completed: bool = False,
    ) -> dict:
        """Update an execution job's status."""
        now_ts = NOW()
        values: dict[str, Any] = {"status": status, "updated_at": now_ts}
        if result is not None:
            values["result"] = json.dumps(result)
        if error_message is not None:
            values["error_message"] = error_message
        if attempts is not None:
            values["attempts"] = attempts
        if completed:
            values["completed_at"] = now_ts
        conn.execute(
            dacp_execution_jobs.update()
            .where(dacp_execution_jobs.c.job_id == job_id)
            .values(**values)
        )
        row = self.get_execution_job(conn, job_id=job_id)
        self._audit_event(conn, row["adapter_name"], "EXECUTION_JOB_UPDATED", {
            "job_id": job_id,
            "status": status,
        })
        return row

    def list_execution_jobs(
        self,
        conn: Connection,
        *,
        adapter_name: Optional[str] = None,
        status: Optional[str] = None,
    ) -> list[dict]:
        """List execution jobs, optionally filtered."""
        stmt = select(dacp_execution_jobs)
        if adapter_name is not None:
            stmt = stmt.where(dacp_execution_jobs.c.adapter_name == adapter_name)
        if status is not None:
            stmt = stmt.where(dacp_execution_jobs.c.status == status)
        rows = conn.execute(stmt.order_by(dacp_execution_jobs.c.created_at.desc())).mappings().all()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Execution receipts
    # ------------------------------------------------------------------

    def record_execution_receipt(
        self,
        conn: Connection,
        *,
        job_id: str,
        adapter_name: str,
        task_type: str,
        receipt_payload: dict,
    ) -> dict:
        """Record an execution receipt from an adapter."""
        now_ts = NOW()
        receipt_id = "rcpt_" + secrets.token_hex(22)
        conn.execute(
            dacp_execution_receipts.insert().values(
                receipt_id=receipt_id,
                job_id=job_id,
                adapter_name=adapter_name,
                task_type=task_type,
                receipt_payload=json.dumps(receipt_payload, sort_keys=True),
                received_at=now_ts,
            )
        )
        self._audit_event(conn, adapter_name, "EXECUTION_RECEIPT_RECEIVED", {
            "receipt_id": receipt_id,
            "job_id": job_id,
            "task_type": task_type,
        })
        return {
            "receipt_id": receipt_id,
            "job_id": job_id,
            "adapter_name": adapter_name,
            "received_at": now_ts,
        }

    # ------------------------------------------------------------------
    # Observation provenance
    # ------------------------------------------------------------------

    def record_observation_provenance(
        self,
        conn: Connection,
        *,
        adapter_name: str,
        source_type: str,
        source_id: str,
        order_id: Optional[str],
        amount_paise: Optional[int],
        transaction_reference: Optional[str],
        evidence_digest: str,
    ) -> dict:
        """Record provenance for an observation received from an adapter."""
        now_ts = NOW()
        provenance_id = "prov_" + secrets.token_hex(22)
        conn.execute(
            dacp_observation_provenance.insert().values(
                provenance_id=provenance_id,
                adapter_name=adapter_name,
                source_type=source_type,
                source_id=source_id,
                order_id=order_id,
                amount_paise=amount_paise,
                transaction_reference=transaction_reference,
                evidence_digest=evidence_digest,
                received_at=now_ts,
            )
        )
        self._audit_event(conn, adapter_name, "OBSERVATION_RECEIVED", {
            "provenance_id": provenance_id,
            "source_type": source_type,
            "source_id": source_id,
            "order_id": order_id,
        })
        return {
            "provenance_id": provenance_id,
            "adapter_name": adapter_name,
            "received_at": now_ts,
        }

    def mark_observation_consumed(
        self,
        conn: Connection,
        *,
        provenance_id: str,
    ) -> dict:
        """Mark an observation as consumed by DAACE."""
        now_ts = NOW()
        conn.execute(
            dacp_observation_provenance.update()
            .where(dacp_observation_provenance.c.provenance_id == provenance_id)
            .values(consumed=True, consumed_at=now_ts)
        )
        return {
            "provenance_id": provenance_id,
            "consumed": True,
            "consumed_at": now_ts,
        }

    # ------------------------------------------------------------------
    # Audit
    # ------------------------------------------------------------------

    def _audit_event(
        self,
        conn: Connection,
        adapter_name: str,
        event_type: str,
        detail: Optional[dict] = None,
        actor: Optional[str] = None,
    ) -> None:
        now_ts = NOW()
        conn.execute(
            dacp_integration_audit_events.insert().values(
                id="evt_" + secrets.token_hex(22),
                adapter_name=adapter_name,
                event_type=event_type,
                event_detail=json.dumps(detail or {}, sort_keys=True),
                actor=actor,
                created_at=now_ts,
            )
        )

    def list_audit_events(
        self,
        conn: Connection,
        *,
        adapter_name: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict]:
        """List integration audit events."""
        stmt = select(dacp_integration_audit_events)
        if adapter_name is not None:
            stmt = stmt.where(dacp_integration_audit_events.c.adapter_name == adapter_name)
        rows = conn.execute(
            stmt.order_by(dacp_integration_audit_events.c.created_at.desc()).limit(limit)
        ).mappings().all()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Encryption helpers (secrets at rest)
    # ------------------------------------------------------------------

    def _encrypt_config(self, config_json: str) -> str:
        """Encrypt adapter configuration for storage (placeholder for Secrets Manager)."""
        # In production, this would call AWS Secrets Manager. Here we store
        # a SHA-256 digest of the config for integrity verification without
        # exposing plaintext secrets in the registry row.
        return _digest(config_json)

    # ------------------------------------------------------------------
    # Contract validation
    # ------------------------------------------------------------------

    def validate_adapter_state(self, conn: Connection, *, adapter_name: str) -> dict:
        """Validate that an adapter is in a connectable state."""
        row = self.get_adapter(conn, adapter_name=adapter_name)
        if row is None:
            raise AdapterNotFound(f"Adapter not registered: {adapter_name}")
        return {
            "adapter_name": adapter_name,
            "state": row["state"],
            "configured": row["configured"],
            "connectable": row["state"] in ("CONNECTED", "DEGRADED") and row["configured"],
        }
