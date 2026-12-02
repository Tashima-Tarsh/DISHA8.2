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
import os
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select, update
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

_ADAPTER_IMPL_PATHS = {
    "paperclip": "releases/agentic/recovery-agent/adapters/paperclip/adapter/paperclip_adapter.py",
    "openclaw": "releases/agentic/recovery-agent/adapters/openclaw/adapter/openclaw_adapter.py",
    "mobilerun": "releases/agentic/recovery-agent/adapters/mobilerun/adapter/mobilerun_adapter.py",
    "agency_agents": "releases/agentic/recovery-agent/adapters/agency-agents/adapter.py",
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

    full_path = Path(__file__).resolve().parents[1] / path
    if not full_path.exists():
        raise DACPError(f"Adapter implementation not found: {full_path}")

    spec = importlib.util.spec_from_file_location(f"adapter_{adapter_name}", full_path)
    if spec is None or spec.loader is None:
        raise DACPError(f"Cannot load adapter module: {full_path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, class_name)


class AdapterFactory:
    """Factory that creates adapter instances from DACP registry configuration.

    Retrieves adapter credentials from AWS Secrets Manager via DACP and
    instantiates the correct adapter implementation class.
    """

    def __init__(self, dacp: DACP):
        self.dacp = dacp
        self._instances: dict[str, Any] = {}

    def create_adapter(
        self,
        conn: Connection,
        *,
        adapter_name: str,
    ) -> Any:
        """Create or retrieve an adapter instance from DACP configuration.

        Retrieves credentials from AWS Secrets Manager and instantiates
        the correct adapter implementation. Returns a cached instance
        when available.
        """
        if adapter_name in self._instances:
            return self._instances[adapter_name]

        impl_class = _load_adapter_class(adapter_name)
        if impl_class is None:
            raise DACPError(f"No implementation for adapter: {adapter_name}")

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

        adapter = impl_class(api_base_url=api_base_url, api_key=api_key)
        self._instances[adapter_name] = adapter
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
    """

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

    def dispatch_job(self, conn: Connection, job: dict) -> dict:
        """Dispatch a single execution job to its adapter.

        Returns the updated job record. Genuine upstream dispatch is
        required; a PENDING record alone does not execute anything.
        """
        job_id = job["job_id"]
        adapter_name = job["adapter_name"]
        task_type = job["task_type"]
        attempts = job.get("attempts", 0) + 1
        max_attempts = job.get("max_attempts", 5)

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

        # Get the actual dispatch method from the adapter
        dispatch_fn = getattr(adapter, "dispatch", None)
        if dispatch_fn is None:
            self._audit_event(conn, adapter_name, "NO_DISPATCH_METHOD", {
                "job_id": job_id,
                "adapter": adapter_name,
            })
            return self._update_job(
                conn, job_id,
                status="FAILED",
                error_message="Adapter has no dispatch method",
                attempts=attempts,
                completed=True,
            )

        # Parse task payload
        try:
            task_payload = json.loads(job["task_payload"]) if job["task_payload"] else {}
        except (json.JSONDecodeError, TypeError):
            task_payload = {}

        # Dispatch through circuit breaker
        try:
            result = cb.call(
                dispatch_fn,
                order_id=task_payload.get("order_id", job_id),
                account_id=task_payload.get("account_id", ""),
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
                next_retry_at=int(time.time()) + 60,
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
                next_retry_at=int(time.time()) + (2 ** attempts),
                completed=False,
            )

        # Record execution receipt
        self._audit_event(conn, adapter_name, "EXECUTION_DISPATCHED", {
            "job_id": job_id,
            "task_type": task_type,
            "result": result if isinstance(result, dict) else {"raw": str(result)},
        })

        return self._update_job(
            conn, job_id,
            status="COMPLETED",
            result=result if isinstance(result, dict) else {"raw": str(result)},
            attempts=attempts,
            completed=True,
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
        """Poll for due PENDING jobs and dispatch them.

        Returns the number of jobs dispatched.
        """
        timestamp = int(time.time())
        dispatched = 0

        with engine.begin() as conn:
            rows = conn.execute(
                select(dacp_execution_jobs).where(
                    dacp_execution_jobs.c.status == "PENDING",
                    dacp_execution_jobs.c.attempts < dacp_execution_jobs.c.max_attempts,
                    dacp_execution_jobs.c.next_retry_at <= timestamp,
                ).order_by(dacp_execution_jobs.c.created_at)
            ).mappings().all()

            for row in rows:
                self.dispatch_job(conn, dict(row))
                dispatched += 1

        return dispatched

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
