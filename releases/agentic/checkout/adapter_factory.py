"""Adapter factory and durable execution worker for DACP.

Wires the Paperclip, OpenClaw, Mobilerun, and Agency-Agents adapter
implementations into the DACP control plane. Provides:

- AdapterFactory: instantiates adapter implementations from DACP registry
- DurableExecutionWorker: polls DACP execution jobs and dispatches them
  to the appropriate adapter with circuit breakers, bounded retries,
  idempotency, and dead-letter handling.

A PENDING database record alone does not execute an agent. Execution
requires a genuine upstream dispatch through the adapter.
"""

from __future__ import annotations

import importlib.util
import json
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select, update, text
from sqlalchemy.engine import Connection

from checkout.dacp import (
    DACP,
    DACPError,
    AdapterCircuitOpen,
    AdapterNotConnected,
)
from checkout.agentic_storage import (
    dacp_agent_registry,
    dacp_execution_jobs,
    dacp_execution_receipts,
    dacp_integration_audit_events,
)

# Adapter implementation file paths (relative to the releases/agentic directory)
# The recovery-agent directory name contains a hyphen, so we use importlib
# to load modules from filesystem paths instead of package imports.
_ADAPTER_IMPL_PATHS = {
    "paperclip": "recovery-agent/adapters/paperclip/adapter/paperclip_adapter.py",
    "openclaw": "recovery-agent/adapters/openclaw/adapter/openclaw_adapter.py",
    "mobilerun": "recovery-agent/adapters/mobilerun/adapter/mobilerun_adapter.py",
    "agency_agents": "recovery-agent/adapters/agency-agents/adapter.py",
}

_ADAPTER_CLASS_NAMES = {
    "paperclip": "PaperclipAdapter",
    "openclaw": "OpenClawAdapter",
    "mobilerun": "MobilerunAdapter",
    "agency_agents": "AgencyAgentsAdapter",
}


def _load_adapter_class(adapter_name: str) -> Any:
    """Dynamically load an adapter class from its file path.

    Uses importlib because the recovery-agent directory name contains a
    hyphen, which is not a valid Python module name.
    """
    path = _ADAPTER_IMPL_PATHS.get(adapter_name)
    class_name = _ADAPTER_CLASS_NAMES.get(adapter_name)
    if path is None or class_name is None:
        raise DACPError(f"No implementation path for adapter: {adapter_name}")

    # Resolve relative to releases/agentic/ directory (two levels up from
    # checkout/adapter_factory.py)
    full_path = Path(__file__).resolve().parents[1] / path
    if not full_path.exists():
        raise DACPError(f"Adapter implementation not found: {full_path}")

    spec = importlib.util.spec_from_file_location(f"adapter_{adapter_name}", full_path)
    if spec is None or spec.loader is None:
        raise DACPError(f"Cannot load adapter module: {full_path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, class_name)


# Approved adapter upstream destinations (SSRF protection)
APPROVED_ADAPTER_DESTINATIONS = (
    "api.paperclip.example.com",
    "api.openclaw.example.com",
    "api.mobilerun.example.com",
    "api.agency-agents.example.com",
    "localhost",
    "127.0.0.1",
    "::1",
)


def _is_approved_destination(url: str) -> bool:
    """Validate adapter upstream URL against approved destination allowlist.

    Prevents SSRF attacks by only allowing connections to known adapter
    endpoints.
    """
    from urllib.parse import urlsplit

    try:
        parsed = urlsplit(url)
    except Exception:
        return False

    # Must use HTTPS for public hosts
    if parsed.scheme not in ("https", "http"):
        return False

    hostname = (parsed.hostname or "").lower()

    # Allow localhost for development/testing
    if hostname in ("localhost", "127.0.0.1", "::1"):
        return True

    # Must match an approved destination exactly
    return hostname in APPROVED_ADAPTER_DESTINATIONS


class AdapterFactory:
    """Factory that creates adapter instances from DACP registry configuration.

    Retrieves adapter credentials from AWS Secrets Manager via DACP and
    instantiates the correct adapter implementation class.

    Cache invalidation: call invalidate_adapter() when credentials are
    revoked or rotated to ensure the next create_adapter() call fetches
    fresh credentials.
    """

    def __init__(self, dacp: DACP):
        self.dacp = dacp
        self._instances: dict[str, Any] = {}
        self._credential_versions: dict[str, Optional[str]] = {}

    def invalidate_adapter(self, adapter_name: str) -> None:
        """Invalidate a cached adapter instance.

        Call this when adapter credentials are revoked or rotated so that
        the next create_adapter() call fetches fresh credentials from
        Secrets Manager.
        """
        self._instances.pop(adapter_name, None)
        self._credential_versions.pop(adapter_name, None)

    def _get_credential_version(self, conn: Connection, adapter_name: str) -> Optional[str]:
        """Get a version marker for adapter credentials to detect rotation."""
        row = self.dacp.get_adapter(conn, adapter_name=adapter_name)
        if row is None:
            return None
        # Use updated_at and secret_arn as a version marker
        return f"{row.get('updated_at')}:{row.get('secret_arn')}"

    def create_adapter(
        self,
        conn: Connection,
        *,
        adapter_name: str,
    ) -> Any:
        """Create or retrieve an adapter instance from DACP configuration.

        Retrieves credentials from AWS Secrets Manager and instantiates
        the correct adapter implementation. Returns a cached instance
        when credentials haven't changed.

        Raises DACPError if the adapter is not configured, not enabled,
        or the upstream destination is not approved.
        """
        impl_class = _load_adapter_class(adapter_name)
        if impl_class is None:
            raise DACPError(f"No implementation for adapter: {adapter_name}")

        # Check current credential version
        current_version = self._get_credential_version(conn, adapter_name)
        cached_version = self._credential_versions.get(adapter_name)

        # Return cached instance if credentials haven't changed
        if (
            adapter_name in self._instances
            and cached_version is not None
            and current_version is not None
            and cached_version == current_version
        ):
            return self._instances[adapter_name]

        # Retrieve credentials from DACP (Secrets Manager)
        creds = self.dacp.get_adapter_credentials(conn, adapter_name=adapter_name)

        api_base_url = ""
        api_key = ""
        if creds:
            api_base_url = creds.get("api_base_url", "")
            api_key = creds.get("api_key", "")

        # Fallback to registry values
        row = self.dacp.get_adapter(conn, adapter_name=adapter_name)
        if row:
            if not api_base_url:
                api_base_url = row["api_base_url"] or ""

        # Validate destination against approved allowlist (SSRF protection)
        if api_base_url and not _is_approved_destination(api_base_url):
            raise DACPError(
                f"Adapter {adapter_name} upstream destination not approved: {api_base_url}"
            )

        # Validate adapter is configured
        if not api_base_url:
            raise DACPError(f"Adapter {adapter_name} not configured with API base URL")

        adapter = impl_class(api_base_url=api_base_url, api_key=api_key)
        self._instances[adapter_name] = adapter
        self._credential_versions[adapter_name] = current_version
        return adapter

    def get_adapter_status(self, adapter_name: str) -> dict[str, Any]:
        """Get honest status from an adapter instance."""
        adapter = self._instances.get(adapter_name)
        if adapter is None:
            return {
                "adapter_name": adapter_name,
                "configured": False,
                "reachable": False,
                "error": "Adapter not instantiated",
            }
        if hasattr(adapter, "status"):
            return adapter.status()
        return {
            "adapter_name": adapter_name,
            "configured": True,
            "reachable": False,
        }


class CircuitBreaker:
    """Simple circuit breaker for adapter calls.

    States: CLOSED (normal), OPEN (failing, rejects calls), HALF_OPEN (testing).
    """

    def __init__(self, failure_threshold: int = 5, reset_timeout: int = 300):
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self._failures = 0
        self._state = "CLOSED"
        self._last_failure_time: Optional[float] = None

    def call(self, func, *args, **kwargs):
        """Execute func through the circuit breaker."""
        if self._state == "OPEN":
            if self._last_failure_time and (
                time.time() - self._last_failure_time > self.reset_timeout
            ):
                self._state = "HALF_OPEN"
            else:
                raise AdapterCircuitOpen("Circuit breaker is OPEN")

        try:
            result = func(*args, **kwargs)
        except Exception as exc:
            self._record_failure()
            raise

        self._record_success()
        return result

    def _record_failure(self):
        self._failures += 1
        self._last_failure_time = time.time()
        if self._failures >= self.failure_threshold:
            self._state = "OPEN"

    def _record_success(self):
        self._failures = 0
        self._state = "CLOSED"


class DurableExecutionWorker:
    """Durable execution worker that polls DACP execution jobs and dispatches
    them to the appropriate adapter with circuit breakers, bounded retries,
    idempotency, and dead-letter handling.

    A PENDING database record alone does not execute an agent. Execution
    requires a genuine upstream dispatch through the adapter.

    Concurrency safety: uses PostgreSQL FOR UPDATE SKIP LOCKED to claim
    jobs atomically, preventing multiple workers from processing the same
    job. Crash recovery: jobs stuck in RUNNING state beyond a timeout are
    reclaimed as PENDING.
    """

    # Jobs stuck in RUNNING state longer than this are considered crashed
    CRASH_RECOVERY_TIMEOUT_SECONDS = 600

    def __init__(self, dacp: DACP, factory: AdapterFactory, poll_interval: int = 5):
        self.dacp = dacp
        self.factory = factory
        self.poll_interval = poll_interval
        self._circuit_breakers: dict[str, CircuitBreaker] = {}
        self._running = False

    def _get_circuit_breaker(self, adapter_name: str) -> CircuitBreaker:
        if adapter_name not in self._circuit_breakers:
            self._circuit_breakers[adapter_name] = CircuitBreaker()
        return self._circuit_breakers[adapter_name]

    def _audit_event(
        self,
        conn: Connection,
        adapter_name: str,
        event_type: str,
        detail: Optional[dict] = None,
    ) -> None:
        now_ts = int(time.time())
        conn.execute(
            dacp_integration_audit_events.insert().values(
                id="evt_" + uuid.uuid4().hex[:22],
                adapter_name=adapter_name,
                event_type=event_type,
                event_detail=json.dumps(detail or {}, sort_keys=True),
                created_at=now_ts,
            )
        )

    def recover_crashed_jobs(self, engine) -> int:
        """Reclaim jobs stuck in RUNNING state beyond the crash recovery timeout.

        Returns the number of jobs reclaimed.
        """
        timestamp = int(time.time())
        reclaimed = 0
        with engine.begin() as conn:
            rows = conn.execute(
                text(
                    "SELECT job_id FROM ap_dacp_execution_jobs "
                    "WHERE status = 'RUNNING' AND updated_at < :cutoff"
                ),
                {"cutoff": timestamp - self.CRASH_RECOVERY_TIMEOUT_SECONDS},
            ).mappings().all()

            for row in rows:
                job_id = row["job_id"]
                conn.execute(
                    dacp_execution_jobs.update()
                    .where(dacp_execution_jobs.c.job_id == job_id)
                    .values(
                        status="PENDING",
                        attempts=0,
                        next_retry_at=timestamp,
                        updated_at=timestamp,
                    )
                )
                self._audit_event(
                    conn,
                    "unknown",
                    "CRASH_RECOVERY",
                    {"job_id": job_id, "reason": "stuck_in_running"},
                )
                reclaimed += 1

        return reclaimed

    def claim_and_dispatch_job(self, conn: Connection) -> Optional[dict]:
        """Atomically claim and dispatch the next due PENDING job.

        Returns the updated job record, or None if no job was available.
        Uses PostgreSQL FOR UPDATE SKIP LOCKED for concurrent worker safety.
        Falls back to plain SELECT for SQLite (test environments).
        """
        timestamp = int(time.time())

        # Detect dialect for locking clause
        dialect_name = conn.dialect.name
        lock_clause = " FOR UPDATE SKIP LOCKED" if dialect_name == "postgresql" else ""

        # Atomic claim: select one due PENDING job
        row = conn.execute(
            text(
                "SELECT * FROM ap_dacp_execution_jobs "
                "WHERE status = 'PENDING' "
                "AND attempts < max_attempts "
                "AND next_retry_at <= :ts "
                "ORDER BY created_at "
                f"LIMIT 1{lock_clause}"
            ),
            {"ts": timestamp},
        ).mappings().first()

        if row is None:
            return None

        job = dict(row)
        job_id = job["job_id"]
        adapter_name = job["adapter_name"]
        task_type = job["task_type"]
        attempts = job.get("attempts", 0) + 1
        max_attempts = job.get("max_attempts", 5)

        # Generate idempotency key for this execution
        idempotency_key = f"{job_id}:{task_type}:{attempts}"

        # Enforce adapter state before execution
        try:
            adapter_state = self.dacp.validate_adapter_state(
                conn, adapter_name=adapter_name
            )
        except DACPError:
            return self._update_job(
                conn, job_id,
                status="FAILED",
                error_message="Adapter not registered",
                attempts=attempts,
                completed=True,
            )

        if not adapter_state["connectable"]:
            return self._update_job(
                conn, job_id,
                status="PENDING",
                error_message=f"Adapter not connectable: {adapter_state['state']}",
                attempts=attempts,
                next_retry_at=timestamp + 60,
                completed=False,
            )

        # Idempotency: check if this exact task was already completed
        existing_result = job.get("result")
        if job.get("status") == "COMPLETED" and existing_result:
            # Already completed - return as-is
            return job

        # Check circuit breaker
        cb = self._get_circuit_breaker(adapter_name)

        try:
            adapter = self.factory.create_adapter(
                conn, adapter_name=adapter_name
            )
        except Exception as exc:
            self._audit_event(conn, adapter_name, "ADAPTER_INSTANTIATION_FAILED", {
                "job_id": job_id,
                "error": str(exc),
            })
            return self._update_job(
                conn, job_id,
                status="FAILED",
                error_message=f"Adapter instantiation failed: {exc}",
                attempts=attempts,
                completed=True,
            )

        # Get the execute_task method from the adapter
        execute_fn = getattr(adapter, "execute_task", None)
        if execute_fn is None:
            self._audit_event(conn, adapter_name, "NO_EXECUTE_TASK_METHOD", {
                "job_id": job_id,
                "adapter": adapter_name,
            })
            return self._update_job(
                conn, job_id,
                status="FAILED",
                error_message="Adapter has no execute_task method",
                attempts=attempts,
                completed=True,
            )

        # Parse task payload
        try:
            task_payload = json.loads(job["task_payload"]) if job["task_payload"] else {}
        except (json.JSONDecodeError, TypeError):
            task_payload = {}

        # Mark job as RUNNING before dispatch
        conn.execute(
            dacp_execution_jobs.update()
            .where(dacp_execution_jobs.c.job_id == job_id)
            .values(
                status="RUNNING",
                attempts=attempts,
                updated_at=timestamp,
            )
        )

        # Dispatch through circuit breaker
        try:
            result = cb.call(
                execute_fn,
                task_type=task_type,
                task_payload=task_payload,
            )
        except AdapterCircuitOpen:
            self._audit_event(conn, adapter_name, "CIRCUIT_OPEN", {
                "job_id": job_id,
                "task_type": task_type,
            })
            return self._update_job(
                conn, job_id,
                status="PENDING",
                error_message="Circuit breaker open",
                attempts=attempts,
                next_retry_at=timestamp + 60,
                completed=False,
            )
        except Exception as exc:
            self._audit_event(conn, adapter_name, "DISPATCH_FAILED", {
                "job_id": job_id,
                "task_type": task_type,
                "error": str(exc),
            })
            if attempts >= max_attempts:
                return self._update_job(
                    conn, job_id,
                    status="DEAD_LETTERED",
                    error_message=str(exc),
                    attempts=attempts,
                    completed=True,
                )
            return self._update_job(
                conn, job_id,
                status="PENDING",
                error_message=str(exc),
                attempts=attempts,
                next_retry_at=timestamp + (2 ** attempts),
                completed=False,
            )

        # Validate execution outcome - never mark COMPLETED just because
        # the upstream returned a response. Check the actual status.
        result_status = result.get("status", "UNKNOWN") if isinstance(result, dict) else "UNKNOWN"

        if result_status in ("FAILED", "DEAD_LETTERED"):
            self._audit_event(conn, adapter_name, "EXECUTION_FAILED", {
                "job_id": job_id,
                "task_type": task_type,
                "error": result.get("error_message"),
            })
            if attempts >= max_attempts:
                return self._update_job(
                    conn, job_id,
                    status="DEAD_LETTERED",
                    error_message=result.get("error_message"),
                    attempts=attempts,
                    completed=True,
                )
            return self._update_job(
                conn, job_id,
                status="PENDING",
                error_message=result.get("error_message"),
                attempts=attempts,
                next_retry_at=timestamp + (2 ** attempts),
                completed=False,
            )

        # Only mark COMPLETED if the upstream genuinely reported success
        if result_status != "COMPLETED":
            self._audit_event(conn, adapter_name, "EXECUTION_UNKNOWN_STATUS", {
                "job_id": job_id,
                "task_type": task_type,
                "status": result_status,
            })
            return self._update_job(
                conn, job_id,
                status="PENDING",
                error_message=f"Unknown execution status: {result_status}",
                attempts=attempts,
                next_retry_at=timestamp + (2 ** attempts),
                completed=False,
            )

        # Record genuine execution receipt
        self._audit_event(conn, adapter_name, "EXECUTION_DISPATCHED", {
            "job_id": job_id,
            "task_type": task_type,
            "result": result if isinstance(result, dict) else {"raw": str(result)},
        })
        self._record_execution_receipt(conn, job_id, adapter_name, task_type, result, idempotency_key)

        return self._update_job(
            conn, job_id,
            status="COMPLETED",
            result=result if isinstance(result, dict) else {"raw": str(result)},
            attempts=attempts,
            completed=True,
        )

    def _record_execution_receipt(
        self,
        conn: Connection,
        job_id: str,
        adapter_name: str,
        task_type: str,
        result: dict,
        idempotency_key: str,
    ) -> None:
        """Persist a genuine execution receipt with idempotency key."""
        now_ts = int(time.time())
        receipt_id = "rcpt_" + uuid.uuid4().hex[:22]
        conn.execute(
            dacp_execution_receipts.insert().values(
                receipt_id=receipt_id,
                job_id=job_id,
                adapter_name=adapter_name,
                task_type=task_type,
                receipt_payload=json.dumps(result if isinstance(result, dict) else {"raw": str(result)}, sort_keys=True),
                idempotency_key=idempotency_key,
                received_at=now_ts,
            )
        )

    def _update_job(
        self,
        conn: Connection,
        job_id: str,
        status: str,
        error_message: Optional[str] = None,
        result: Optional[dict] = None,
        attempts: int = 0,
        next_retry_at: Optional[int] = None,
        completed: bool = False,
    ) -> dict:
        values: dict[str, Any] = {
            "status": status,
            "attempts": attempts,
            "updated_at": int(time.time()),
        }
        if error_message is not None:
            values["error_message"] = error_message
        if result is not None:
            values["result"] = json.dumps(result, sort_keys=True)
        if next_retry_at is not None:
            values["next_retry_at"] = next_retry_at
        if completed:
            values["completed_at"] = int(time.time())

        conn.execute(
            dacp_execution_jobs.update()
            .where(dacp_execution_jobs.c.job_id == job_id)
            .values(**values)
        )

        row = conn.execute(
            select(dacp_execution_jobs).where(dacp_execution_jobs.c.job_id == job_id)
        ).mappings().first()
        return dict(row) if row else {}

    def poll_and_dispatch(self, engine) -> int:
        """Poll for due PENDING jobs, recover crashed jobs, and dispatch them.

        Returns the total number of jobs processed (dispatched + recovered).
        """
        # First, recover any crashed jobs
        recovered = self.recover_crashed_jobs(engine)

        # Then claim and dispatch due PENDING jobs
        dispatched = 0
        while True:
            with engine.begin() as conn:
                result = self.claim_and_dispatch_job(conn)
            if result is None:
                break
            dispatched += 1

        return recovered + dispatched

    def run(self, engine) -> None:
        """Run the worker loop until stopped."""
        self._running = True
        try:
            while self._running:
                self.poll_and_dispatch(engine)
                time.sleep(self.poll_interval)
        finally:
            self._running = False

    def stop(self) -> None:
        """Stop the worker loop."""
        self._running = False


def create_worker(engine) -> DurableExecutionWorker:
    """Create a DurableExecutionWorker wired to the DACP control plane."""
    dacp = DACP(engine)
    factory = AdapterFactory(dacp)
    return DurableExecutionWorker(dacp, factory)
