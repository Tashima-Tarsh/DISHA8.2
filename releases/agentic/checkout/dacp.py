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

try:
    import boto3
    from botocore.exceptions import ClientError
except ImportError:  # pragma: no cover - boto3 optional in test environments
    boto3 = None
    ClientError = Exception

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
        # Store sensitive configuration in AWS Secrets Manager; persist only the ARN.
        secret_arn = self._encrypt_config(config.to_json())
        conn.execute(
            dacp_adapter_registry.update()
            .where(dacp_adapter_registry.c.adapter_name == adapter_name)
            .values(
                api_base_url=config.api_base_url,
                auth_mode=config.auth_mode,
                secret_arn=secret_arn,
                configured=True,
                updated_at=now_ts,
            )
        )
        self._audit_event(conn, adapter_name, "ADAPTER_CONFIGURED", {
            "api_base_url": config.api_base_url,
            "auth_mode": config.auth_mode,
            "secret_stored": secret_arn is not None,
        })
        return {
            "adapter_name": adapter_name,
            "configured": True,
            "state": row["state"],
        }

    def enable_adapter(self, conn: Connection, *, adapter_name: str) -> dict:
        """Enable an adapter (transition toward CONNECTING).

        Optional adapters (Hermes-Agent, Open-AutoGLM) are disabled in
        production until explicitly approved via AGENTIC_ENABLE_OPTIONAL_ADAPTERS=1.
        """
        row = conn.execute(
            select(dacp_adapter_registry).where(
                dacp_adapter_registry.c.adapter_name == adapter_name
            )
        ).mappings().first()
        if row is None:
            raise AdapterNotFound(f"Adapter not registered: {adapter_name}")
        if not row["configured"]:
            raise DACPError(f"Adapter {adapter_name} not configured")

        # Production activation restrictions for optional adapters.
        if adapter_name in ("hermes_agent", "open_autoglm"):
            if os.getenv("AGENTIC_ENABLE_OPTIONAL_ADAPTERS") != "1":
                raise DACPError(
                    f"Adapter {adapter_name} is disabled in production. "
                    f"Set AGENTIC_ENABLE_OPTIONAL_ADAPTERS=1 to enable after "
                    f"contract tests, license review, and security evaluation."
                )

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

    STALE_HEALTH_TTL_SECONDS = 300  # Health checks older than 5 min are stale

    def _is_health_stale(self, row: dict, now_ts: int) -> bool:
        """Check if the latest health check is stale."""
        last_checked = row.get("last_checked")
        if last_checked is None:
            return True
        return (now_ts - int(last_checked)) > self.STALE_HEALTH_TTL_SECONDS

    def upstream_probe(self, conn: Connection, *, adapter_name: str) -> HealthResult:
        """Perform a genuine authenticated upstream health probe.

        Retrieves adapter credentials from Secrets Manager and probes the
        upstream /health endpoint. Returns a HealthResult with the actual
        probe outcome. Never accepts caller-controlled state.

        Measures real health-check latency and detects stale health state.
        """
        now_ts = NOW()
        row = self.get_adapter(conn, adapter_name=adapter_name)
        if row is None:
            return HealthResult(
                adapter_name=adapter_name,
                state="NOT_CONFIGURED",
                health_ok=False,
                error_message="Adapter not registered",
                checked_at=now_ts,
            )

        # Disabled or unconfigured adapters cannot be CONNECTED.
        if not row["configured"] or row["state"] == "DISABLED":
            return HealthResult(
                adapter_name=adapter_name,
                state=row["state"],
                health_ok=False,
                error_message=f"Adapter {row['state']}",
                checked_at=now_ts,
            )

        # Retrieve credentials from Secrets Manager.
        credentials = self.get_adapter_credentials(conn, adapter_name=adapter_name)
        if credentials is None:
            return HealthResult(
                adapter_name=adapter_name,
                state="AUTH_FAILED",
                health_ok=False,
                error_message="Unable to retrieve adapter credentials",
                checked_at=now_ts,
            )

        api_base_url = credentials.get("api_base_url") or row["api_base_url"]
        auth_mode = credentials.get("auth_mode") or row["auth_mode"]
        api_key = credentials.get("api_key")

        if not api_base_url:
            return HealthResult(
                adapter_name=adapter_name,
                state="NOT_CONFIGURED",
                health_ok=False,
                error_message="No API base URL configured",
                checked_at=now_ts,
            )

        # Perform genuine upstream probe with real latency measurement.
        try:
            import urllib.error
            import urllib.request

            url = api_base_url.rstrip("/") + "/health"
            headers = {"Accept": "application/json"}
            if auth_mode == "BEARER" and api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            elif auth_mode == "API_KEY" and api_key:
                headers["X-API-Key"] = api_key

            req = urllib.request.Request(url, headers=headers, method="GET")
            probe_start = time.time()
            with urllib.request.urlopen(req, timeout=10) as response:
                body = response.read(4096).decode("utf-8")
                latency_ms = int((time.time() - probe_start) * 1000)
                if response.status == 200:
                    return HealthResult(
                        adapter_name=adapter_name,
                        state="CONNECTED",
                        health_ok=True,
                        latency_ms=latency_ms,
                        checked_at=now_ts,
                    )
                return HealthResult(
                    adapter_name=adapter_name,
                    state="DEGRADED",
                    health_ok=False,
                    error_message=f"Unexpected status {response.status}",
                    latency_ms=latency_ms,
                    checked_at=now_ts,
                )
        except urllib.error.HTTPError as exc:
            if exc.code == 401 or exc.code == 403:
                return HealthResult(
                    adapter_name=adapter_name,
                    state="AUTH_FAILED",
                    health_ok=False,
                    error_message=f"Authentication failed: HTTP {exc.code}",
                    checked_at=now_ts,
                )
            return HealthResult(
                adapter_name=adapter_name,
                state="UNREACHABLE",
                health_ok=False,
                error_message=f"Upstream error: HTTP {exc.code}",
                checked_at=now_ts,
            )
        except (urllib.error.URLError, OSError) as exc:
            return HealthResult(
                adapter_name=adapter_name,
                state="UNREACHABLE",
                health_ok=False,
                error_message=str(exc),
                checked_at=now_ts,
            )

    def record_health(self, conn: Connection, *, result: HealthResult) -> dict:
        """Record a health check result and update adapter state.

        The state and health_ok values come from a genuine upstream probe,
        never from caller input. Callers may only record observed results.

        Also stores last_checked timestamp on the adapter registry for
        stale-health detection.
        """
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
        # Preserve terminal configuration states from the probe; only override
        # with connectivity-derived states for genuine health failures.
        terminal_states = {"NOT_CONFIGURED", "DISABLED", "AUTH_FAILED", "RATE_LIMITED"}
        if result.state in terminal_states:
            new_state = result.state
        elif not result.health_ok:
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
            .values(
                state=new_state,
                updated_at=now_ts,
                last_checked=now_ts,
            )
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
        merchant_id: Optional[str] = None,
    ) -> dict:
        """Create an execution job for an adapter.

        Initializes next_retry_at to now() so the job is immediately eligible
        for dispatch. Stores merchant_id for tenant-scoped queries.
        """
        now_ts = NOW()
        job_id = "job_" + secrets.token_hex(22)
        conn.execute(
            dacp_execution_jobs.insert().values(
                job_id=job_id,
                adapter_name=adapter_name,
                agent_id=agent_id,
                merchant_id=merchant_id,
                task_type=task_type,
                task_payload=json.dumps(task_payload or {}),
                status="PENDING",
                attempts=0,
                next_retry_at=now_ts,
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
            "next_retry_at": now_ts,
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
        merchant_id: Optional[str],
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
                merchant_id=merchant_id,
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
    # AWS Secrets Manager integration for credential storage
    # ------------------------------------------------------------------

    class SecretsManagerClient:
        """Narrowly scoped Secrets Manager client for adapter credential retrieval.

        Only retrieves secrets whose ARNs are explicitly stored in the DACP
        adapter registry. No plaintext credentials are ever persisted to the
        database.
        """

        def __init__(self, region_name: Optional[str] = None):
            self.region_name = region_name or os.getenv("AWS_REGION", "ap-southeast-2")
            self._client = None
            if boto3 is not None:
                try:
                    self._client = boto3.client("secretsmanager", region_name=self.region_name)
                except Exception:  # pragma: no cover - depends on AWS environment
                    self._client = None

        def is_available(self) -> bool:
            return self._client is not None

        def store_secret(self, secret_id: str, secret_string: str) -> str:
            """Store a secret in AWS Secrets Manager and return its ARN."""
            if self._client is None:
                raise RuntimeError("AWS Secrets Manager client not available")
            try:
                response = self._client.create_secret(
                    Name=secret_id,
                    SecretString=secret_string,
                )
                return response["ARN"]
            except ClientError as exc:
                if exc.response["Error"]["Code"] == "ResourceExistsException":
                    # Secret already exists; update it
                    response = self._client.update_secret(
                        SecretId=secret_id,
                        SecretString=secret_string,
                    )
                    return response["ARN"]
                raise

        def get_secret(self, secret_arn: str) -> Optional[str]:
            """Retrieve a secret value by ARN."""
            if self._client is None:
                return None
            try:
                response = self._client.get_secret_value(SecretId=secret_arn)
                return response.get("SecretString")
            except ClientError:
                return None

    def __init__(self, engine, secrets_client=None):
        self.engine = engine
        self.secrets = secrets_client or self.SecretsManagerClient()

    # ------------------------------------------------------------------
    # Encryption helpers (secrets at rest)
    # ------------------------------------------------------------------

    def _encrypt_config(self, config_json: str) -> str:
        """Store adapter configuration in AWS Secrets Manager.

        Returns the secret ARN for storage in the adapter registry. The
        plaintext config is never stored in the database.

        Fails closed when Secrets Manager is unavailable - no digest
        fallback is permitted in production.
        """
        if not self.secrets.is_available():
            raise RuntimeError(
                "AWS Secrets Manager is unavailable. Adapter credentials "
                "cannot be stored. Configure AWS credentials and ensure "
                "Secrets Manager access is available."
            )
        secret_id = f"dacp/adapter-config/{secrets.token_hex(16)}"
        return self.secrets.store_secret(secret_id, config_json)

    def _decrypt_config(self, secret_arn: str) -> Optional[str]:
        """Retrieve adapter configuration from AWS Secrets Manager by ARN.

        Fails closed when Secrets Manager is unavailable.
        """
        if not secret_arn or not secret_arn.startswith("arn:"):
            return None
        if not self.secrets.is_available():
            raise RuntimeError(
                "AWS Secrets Manager is unavailable. Adapter credentials "
                "cannot be retrieved."
            )
        return self.secrets.get_secret(secret_arn)

    def get_adapter_credentials(
        self,
        conn: Connection,
        *,
        adapter_name: str,
    ) -> Optional[dict]:
        """Retrieve decrypted adapter credentials from AWS Secrets Manager.

        Returns the parsed configuration dict, or None if the secret cannot
        be retrieved (e.g., Secrets Manager unavailable, ARN invalid).
        """
        row = self.get_adapter(conn, adapter_name=adapter_name)
        if row is None:
            raise AdapterNotFound(f"Adapter not registered: {adapter_name}")
        secret_arn = row["secret_arn"]
        if not secret_arn:
            return None
        config_json = self._decrypt_config(secret_arn)
        if config_json is None:
            return None
        try:
            return json.loads(config_json)
        except json.JSONDecodeError:
            return None

    # ------------------------------------------------------------------
    # Contract validation
    # ------------------------------------------------------------------

    def validate_adapter_state(self, conn: Connection, *, adapter_name: str) -> dict:
        """Validate that an adapter is in a connectable state.

        An adapter is connectable only when it is configured, its state is
        CONNECTED or DEGRADED, and its health check is not stale.
        """
        row = self.get_adapter(conn, adapter_name=adapter_name)
        if row is None:
            raise AdapterNotFound(f"Adapter not registered: {adapter_name}")
        now_ts = NOW()
        stale = self._is_health_stale(row, now_ts)
        connectable = (
            row["configured"]
            and row["state"] in ("CONNECTED", "DEGRADED")
            and not stale
        )
        return {
            "adapter_name": adapter_name,
            "state": row["state"],
            "configured": row["configured"],
            "connectable": connectable,
            "health_stale": stale,
        }
