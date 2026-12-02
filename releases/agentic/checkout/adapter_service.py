"""HTTP service wrapper for DISHA DACP adapters.

Exposes each adapter as a small HTTP service with:
  GET /health — health check with real latency
  POST /execute — execute a typed task (task_type + task_payload)
  GET /status — adapter configuration and reachability status

The service reads configuration from environment variables:
  ADAPTER_NAME — paperclip|openclaw|mobilerun|agency_agents
  ADAPTER_API_BASE_URL — upstream API base URL
  ADAPTER_API_KEY — upstream API key (optional)
  ADAPTER_PORT — HTTP port (default 8080)

Adapter modules are copied directly into /app at build time.
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Any, Optional

# Ensure local adapter modules are importable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel

# Import adapter implementations (flat module names)
try:
    from paperclip_adapter import PaperclipAdapter
except Exception:  # pragma: no cover - module may not be copied in all images
    PaperclipAdapter = None  # type: ignore[assignment]

try:
    from openclaw_adapter import OpenClawAdapter
except Exception:  # pragma: no cover
    OpenClawAdapter = None  # type: ignore[assignment]

try:
    from mobilerun_adapter import MobilerunAdapter
except Exception:  # pragma: no cover
    MobilerunAdapter = None  # type: ignore[assignment]

try:
    from agency_adapter import AgencyAgentsAdapter
except Exception:  # pragma: no cover
    AgencyAgentsAdapter = None  # type: ignore[assignment]

_ADAPTER_CLASSES = {
    "paperclip": PaperclipAdapter,
    "openclaw": OpenClawAdapter,
    "mobilerun": MobilerunAdapter,
    "agency_agents": AgencyAgentsAdapter,
}

app = FastAPI(title="DACP Adapter Service", docs_url=None, redoc_url=None, openapi_url=None)

_ADAPTER_NAME = os.getenv("ADAPTER_NAME", "").strip()
_ADAPTER_API_BASE_URL = os.getenv("ADAPTER_API_BASE_URL", "").strip()
_ADAPTER_API_KEY = os.getenv("ADAPTER_API_KEY", "").strip()
_ADAPTER_PORT = int(os.getenv("ADAPTER_PORT", "8080"))
_ADAPTER_SERVICE_TOKEN = os.getenv("ADAPTER_SERVICE_TOKEN", "").strip()


def _verify_token(authorization: Optional[str] = None):
    """Verify Bearer token for service-to-service communication.

    Fails closed: if ADAPTER_SERVICE_TOKEN is not configured, all requests
    are rejected. This prevents the adapter service from accepting
    unauthenticated calls in production when no service token is configured.
    """
    if not _ADAPTER_SERVICE_TOKEN:
        raise HTTPException(401, "Adapter service token not configured")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid Authorization header")
    token = authorization[7:]  # Strip "Bearer "
    if token != _ADAPTER_SERVICE_TOKEN:
        raise HTTPException(401, "Invalid token")

_adapter_instance: Optional[Any] = None
_adapter_started_at: Optional[float] = None


def _get_adapter() -> Any:
    global _adapter_instance, _adapter_started_at
    if _adapter_instance is None:
        if _ADAPTER_NAME not in _ADAPTER_CLASSES:
            raise HTTPException(500, f"Unknown adapter: {_ADAPTER_NAME}")
        cls = _ADAPTER_CLASSES[_ADAPTER_NAME]
        if cls is None:
            raise HTTPException(500, f"Adapter module not available: {_ADAPTER_NAME}")
        _adapter_instance = cls(
            api_base_url=_ADAPTER_API_BASE_URL,
            api_key=_ADAPTER_API_KEY,
        )
        _adapter_started_at = time.time()
    return _adapter_instance


class ExecuteRequest(BaseModel):
    task_type: str
    task_payload: Optional[dict] = None


@app.get("/health")
def health():
    """Health check with real latency measurement."""
    start = time.time()
    try:
        adapter = _get_adapter()
        status = adapter.status()
        latency_ms = int((time.time() - start) * 1000)
        return {
            "adapter": _ADAPTER_NAME,
            "state": status.get("state", "UNKNOWN"),
            "health_ok": status.get("reachable", False),
            "latency_ms": latency_ms,
            "configured": status.get("configured", False),
            "error_message": status.get("error_message"),
        }
    except Exception as exc:  # noqa: BLE001
        latency_ms = int((time.time() - start) * 1000)
        return {
            "adapter": _ADAPTER_NAME,
            "state": "ERROR",
            "health_ok": False,
            "latency_ms": latency_ms,
            "configured": bool(_ADAPTER_API_BASE_URL),
            "error_message": str(exc),
        }


@app.post("/execute")
def execute(req: ExecuteRequest, authorization: Optional[str] = Header(None)):
    """Execute a typed task against the adapter."""
    _verify_token(authorization)
    try:
        adapter = _get_adapter()
        execute_fn = getattr(adapter, "execute_task", None)
        if execute_fn is None:
            raise HTTPException(500, "Adapter has no execute_task method")
        result = execute_fn(req.task_type, req.task_payload or {})
        return result
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, str(exc))


@app.get("/status")
def status(authorization: Optional[str] = Header(None)):
    """Adapter configuration and reachability status."""
    _verify_token(authorization)
    try:
        adapter = _get_adapter()
        status = adapter.status()
        return {
            "adapter": _ADAPTER_NAME,
            "configured": bool(_ADAPTER_API_BASE_URL),
            "upstream_url": _ADAPTER_API_BASE_URL,
            "started_at": _adapter_started_at,
            **status,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "adapter": _ADAPTER_NAME,
            "configured": bool(_ADAPTER_API_BASE_URL),
            "upstream_url": _ADAPTER_API_BASE_URL,
            "error": str(exc),
        }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=_ADAPTER_PORT)
