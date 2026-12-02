"""Dispatch durable jobs using opaque IDs and accept pending acknowledgments only.

A pending acknowledgment from n8n remains pending. It is never translated
into payment verification or completed execution. Only DAACE deterministic
matching and certification can establish observation state.
"""

from __future__ import annotations

import json
import os
import time
import hashlib
from typing import Any, Optional, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, urlopen

from sqlalchemy import select

from checkout.agentic_api import event
from checkout.agentic_storage import callback_outbox, jobs, make_engine, orders


class EvidenceProvider(Protocol):
    def dispatch(self, order_id: str, account_id: str) -> dict[str, Any]: ...


class N8nProvider:
    """Authenticated n8n webhook dispatch provider.

    Accepts any HTTPS webhook URL (no Railway restriction). Sends durable
    job payloads to n8n and returns the real execution response. A pending
    acknowledgment is never treated as settlement.

    Includes a circuit breaker that opens after repeated failures to
    prevent cascading calls to an unhealthy upstream.
    """

    _CIRCUIT_FAILURE_THRESHOLD = 5
    _CIRCUIT_RESET_TIMEOUT = 300  # seconds

    def __init__(self, url: str, token: str):
        endpoint = urlsplit(url)
        scheme = endpoint.scheme
        hostname = (endpoint.hostname or "").lower()
        # HTTPS is required for public hosts; HTTP is allowed only for
        # private/internal domains (localhost, .internal, RFC1918 IPs).
        if scheme == "https":
            pass
        elif scheme == "http" and _is_private_host(hostname):
            pass
        else:
            raise RuntimeError("n8n webhook must use HTTPS (or HTTP for private/internal hosts)")
        if not endpoint.hostname:
            raise RuntimeError("n8n webhook must have a valid hostname")
        if len(token) < 43:
            raise RuntimeError("n8n token must be at least 43 characters")
        # Port must be 5678, path must be exact, no query/fragment.
        if endpoint.port not in (None, 5678):
            raise RuntimeError("n8n webhook must use port 5678")
        if endpoint.path != "/webhook/agentic-pay-dispatch":
            raise RuntimeError("n8n webhook path must be /webhook/agentic-pay-dispatch")
        if endpoint.query or endpoint.fragment:
            raise RuntimeError("n8n webhook must not include query or fragment")
        if endpoint.username or endpoint.password:
            raise RuntimeError("n8n webhook must not include userinfo")
        self.url = url
        self.token = token
        self._circuit_failures = 0
        self._circuit_state = "CLOSED"
        self._circuit_last_failure: Optional[float] = None

    def _circuit_closed(self) -> bool:
        if self._circuit_state == "OPEN":
            if self._circuit_last_failure and (
                time.time() - self._circuit_last_failure > self._CIRCUIT_RESET_TIMEOUT
            ):
                self._circuit_state = "HALF_OPEN"
                return True
            return False
        return True

    def _circuit_record_failure(self):
        self._circuit_failures += 1
        self._circuit_last_failure = time.time()
        if self._circuit_failures >= self._CIRCUIT_FAILURE_THRESHOLD:
            self._circuit_state = "OPEN"

    def _circuit_record_success(self):
        self._circuit_failures = 0
        self._circuit_state = "CLOSED"

    def dispatch(self, order_id: str, account_id: str) -> dict[str, Any]:
        if not self._circuit_closed():
            raise URLError("Circuit breaker is OPEN for n8n upstream")
        payload = json.dumps({"order_id": order_id, "account_id": account_id}).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.token}",
            "Idempotency-Key": order_id,
            "X-Disha-Event": "VERIFICATION_REQUESTED",
        }
        req = Request(self.url, data=payload, headers=headers, method="POST")
        try:
            with urlopen(req, timeout=10) as response:
                body = response.read(8192).decode("utf-8")
        except HTTPError as exc:
            body = exc.read(8192).decode("utf-8", errors="replace")
            self._circuit_record_failure()
            raise URLError(f"n8n returned HTTP {exc.code}: {body}") from exc
        except (URLError, OSError) as exc:
            self._circuit_record_failure()
            raise
        self._circuit_record_success()
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return {"raw": body}


def _is_private_host(hostname: str) -> bool:
    """Return True for localhost, .internal domains, and RFC1918 IP addresses."""
    if hostname in {"localhost", "127.0.0.1", "::1"}:
        return True
    if hostname.endswith(".internal") or hostname.endswith(".disha.internal"):
        return True
    # RFC1918 private IPv4 ranges
    parts = hostname.split(".")
    if len(parts) == 4 and all(p.isdigit() for p in parts):
        octets = [int(p) for p in parts]
        if octets[0] == 10:
            return True
        if octets[0] == 172 and 16 <= octets[1] <= 31:
            return True
        if octets[0] == 192 and octets[1] == 168:
            return True
    return False


def dispatch_next(engine, provider: EvidenceProvider) -> bool:
    """Dispatch the next due verification job to n8n.

    Returns True if a job was dispatched, False if none due.
    n8n execution results are recorded as execution receipts; a pending
    acknowledgment is not translated into settlement.
    """
    timestamp = int(time.time())
    with engine.begin() as conn:
        row = conn.execute(
            select(jobs, orders.c.account_id, orders.c.merchant_id).join(orders)
            .where(
                jobs.c.attempts < 5,
                jobs.c.dispatched == 0,
                jobs.c.retry_at <= timestamp,
                orders.c.status == "PENDING",
                orders.c.expires > timestamp,
            )
            .order_by(jobs.c.created)
            .limit(1)
            .with_for_update(of=jobs, skip_locked=True)
        ).mappings().first()
        if row is None:
            return False

        attempts = row["attempts"] + 1
        try:
            result = provider.dispatch(row["order_id"], row["account_id"]) or {}
        except (OSError, URLError, ValueError):
            state = {"attempts": attempts, "retry_at": timestamp + 2 ** attempts}
            event(conn, row["merchant_id"], "DISPATCH_RETRY" if attempts < 5 else "DISPATCH_EXHAUSTED")
        else:
            # Record the real n8n execution result as an execution receipt.
            execution_id = result.get("execution_id") or result.get("id") or row["order_id"]
            status = str(result.get("status", "PENDING"))
            body = json.dumps({"n8n_response": result, "order_id": row["order_id"]}, sort_keys=True)
            existing = conn.execute(
                select(callback_outbox.c.id).where(
                    callback_outbox.c.order_id == row["order_id"],
                    callback_outbox.c.event_type == "N8N_EXECUTION",
                    callback_outbox.c.delivered_at.is_not(None),
                ).limit(1)
            ).scalar()
            if existing is None:
                conn.execute(
                    callback_outbox.insert().values(
                        id="cb_" + os.urandom(22).hex(),
                        order_id=row["order_id"],
                        daace_id=None,
                        merchant_id=row["merchant_id"],
                        callback_url=os.getenv("AGENTIC_N8N_WEBHOOK", ""),
                        event_type="N8N_EXECUTION",
                        payload_hash=hashlib.sha256(body.encode()).hexdigest(),
                        payload_json=body,
                        attempts=0,
                        max_attempts=10,
                        next_retry_at=timestamp,
                        created_at=timestamp,
                        delivered_at=timestamp,
                    )
                )
            event(conn, row["merchant_id"], "DISPATCH_ACKNOWLEDGED")
            # A pending acknowledgment remains pending. Do not mark as verified.
            state = {
                "attempts": attempts,
                "dispatched": 1,
                "retry_at": 0,
            }
        conn.execute(
            jobs.update().where(jobs.c.order_id == row["order_id"]).values(**state)
        )
        return True


def main():
    webhook = os.environ.get("AGENTIC_N8N_WEBHOOK")
    token = os.environ.get("AGENTIC_N8N_TOKEN")
    if not webhook or not token:
        raise RuntimeError("Set AGENTIC_N8N_WEBHOOK and AGENTIC_N8N_TOKEN")
    provider = N8nProvider(webhook, token)
    engine = make_engine()
    try:
        while True:
            if not dispatch_next(engine, provider):
                time.sleep(1)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
