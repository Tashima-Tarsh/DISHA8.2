"""Operator-only vision research. No payment writes or receipt storage."""
import os
import hashlib
import hmac
import re
import time
from collections import deque
import subprocess
from pathlib import Path
from threading import BoundedSemaphore, Lock

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response
from starlette.concurrency import run_in_threadpool

from checkout.agentic_api import checkout_order, checkout_info, require_open_checkout, now
from checkout.agentic_storage import receipt_observations
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from checkout.agentic_login import require_session
from checkout.agentic_vision import MAX_BYTES, analyze_image

router = APIRouter()
slots = BoundedSemaphore(2)

def authorize(request, order_id):
    if os.getenv("AGENTIC_VISION_LAB") != "1":
        raise HTTPException(404, "Vision lab disabled")
    identity = require_session(request)
    with request.app.state.engine.connect() as conn:
        order = checkout_order(conn, order_id)
        if order["merchant_id"] != identity.merchant_id:
            raise HTTPException(404, "Order not found")
    return checkout_info(request, order_id)["amount_minor"]

@router.get("/checkout/{order_id}/vision")
def vision_page(request: Request, order_id: str):
    authorize(request, order_id)
    return FileResponse(Path(__file__).parent / "agentic_assets" / "vision.html")

@router.get("/api/checkout/{order_id}/vision")
def vision_availability(request: Request, order_id: str):
    authorize(request, order_id)
    return {"enabled": True, "research_only": True}

@router.post("/api/checkout/{order_id}/vision")
async def vision_result(request: Request, order_id: str):
    expected = await run_in_threadpool(authorize, request, order_id)
    if request.headers.get("content-type", "").split(";")[0] not in {"image/png", "image/jpeg", "image/webp"}:
        raise HTTPException(415, "Choose a PNG, JPEG or WebP image")
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Vision lab busy")
    try:
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "Image too large")
            body.extend(chunk)
        try:
            return await run_in_threadpool(analyze_image, bytes(body), expected)
        except ValueError:
            raise HTTPException(422, "Unsupported or invalid image")
        except (subprocess.SubprocessError, OSError):
            raise HTTPException(503, "Vision engine unavailable")
    finally:
        slots.release()


# Server-to-server receipt-only research transport. Disabled by default.
# Never provide the dedicated credential to a customer browser.
_frame_lock = Lock()
_frame_times = deque()

def authorize_transport(request):
    if os.getenv("AGENTIC_RECEIPT_INGEST") != "1":
        raise HTTPException(404, "Receipt transport disabled")
    token = os.getenv("AGENTIC_RECEIPT_TOKEN", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", token):
        raise HTTPException(503, "Receipt transport not configured")
    supplied = request.headers.get("authorization", "")
    if not supplied.isascii() or not hmac.compare_digest(supplied, "Bearer " + token):
        raise HTTPException(401, "Receipt transport authentication required")
    with _frame_lock:
        timestamp = time.monotonic()
        while _frame_times and _frame_times[0] <= timestamp - 60:
            _frame_times.popleft()
        if len(_frame_times) >= 30:
            raise HTTPException(429, "Receipt transport busy")
        _frame_times.append(timestamp)

def observation_result(order_id, **extra):
    return dict(recognized=True, receipt_observation={
        "order_id": order_id, "decision": "VISUAL_SUCCESS",
        "advance_research": True, "financially_verified": False,
        "checkout_changed": False}, **extra)

@router.post("/api/checkout/{order_id}/receipt-observation")
async def receipt_observation(request: Request, order_id: str, dry_run: bool = False):
    authorize_transport(request)
    synthetic = request.headers.get("x-agentic-synthetic") == "1"
    if synthetic != dry_run:
        raise HTTPException(403, "Synthetic frames are dry-run only")
    expected = await run_in_threadpool(checkout_info, request, order_id)
    if request.headers.get("content-type", "").split(";")[0] not in {"image/png", "image/jpeg", "image/webp"}:
        raise HTTPException(415, "Unsupported receipt format")
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Vision lab busy")
    try:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "Image too large")
            data.extend(chunk)
        try:
            result = await run_in_threadpool(analyze_image, bytes(data), expected["amount_minor"], expected["upi_id"])
        except ValueError:
            raise HTTPException(422, "Invalid receipt")
        except (subprocess.SubprocessError, OSError):
            raise HTTPException(503, "Vision engine unavailable")
    finally:
        slots.release()
    if result["decision"] != "VISUAL_SUCCESS":
        return {"recognized": False, "decision": result["decision"],
                "financially_verified": False, "checkout_changed": False}
    reference = result.get("reference_digest", "")
    if not re.fullmatch(r"[0-9a-f]{64}", reference):
        raise HTTPException(422, "Missing reference fingerprint")
    if dry_run:
        return observation_result(order_id, dry_run=True)
    frame = hashlib.sha256(data).hexdigest()
    # Atomic uniqueness across orders even when images are re-encoded.
    try:
        with request.app.state.engine.begin() as conn:
            order = checkout_order(conn, order_id, lock=True)
            require_open_checkout(order)
            previous = conn.execute(select(receipt_observations).where(
                receipt_observations.c.order_id == order_id)).mappings().first()
            if previous is not None:
                if previous["reference_digest"] == reference:
                    return observation_result(order_id, replayed=True)
                raise HTTPException(409, "Order already has a receipt observation")
            conn.execute(receipt_observations.insert().values(
                order_id=order_id, frame_digest=frame, reference_digest=reference,
                decision="VISUAL_SUCCESS", created=now(), expires=order["expires"]))
    except IntegrityError:
        raise HTTPException(409, "Receipt already observed for another checkout") from None
    return observation_result(order_id)

# Explicit, receipt-only DAACE observation. Never authoritative bank evidence.
import logging
from checkout import agentic_daace
from checkout.agentic_login import require_same_origin
from checkout.agentic_vision import analyze_live_frame

_daace_vision_log = logging.getLogger(__name__)
_daace_vision_lock = Lock()
_daace_vision_attempts = deque()


def _active_daace_receipt(request, daace_id):
    if not re.fullmatch(r"daace_[0-9a-f]{40}", daace_id):
        raise HTTPException(404, "Collection not found")
    with request.app.state.engine.connect() as conn:
        instance = agentic_daace.get_daace(conn, daace_id)
    if not instance:
        raise HTTPException(404, "Collection not found")
    deadline = instance.get("observation_window_ends_at")
    if (instance["terminal"] or instance["state"] not in {"COPIED", "OBSERVING"}
            or not deadline or deadline <= now()):
        raise HTTPException(410, "Observation window closed")
    return instance


def _reserve_daace_vision_attempt():
    with _daace_vision_lock:
        stamp = time.monotonic()
        while _daace_vision_attempts and _daace_vision_attempts[0] <= stamp - 60:
            _daace_vision_attempts.popleft()
        if len(_daace_vision_attempts) >= 30:
            raise HTTPException(429, "Vision observation busy")
        _daace_vision_attempts.append(stamp)


_DIAGNOSTIC_EVENTS = frozenset({
    "VISION_TRIGGERED", "VISION_UNSUPPORTED", "VISION_EXPIRED",
    "VISION_PERMISSION_REQUESTED", "VISION_CAPTURE_STARTED", "VISION_CAPTURE_FAILED",
    "VISION_SOURCE_REJECTED", "VISION_BROWSER_AWAY", "VISION_BROWSER_RETURNED",
    "VISION_FRAME_SENT", "VISION_FRAME_FAILED", "VISION_HTTP_REJECTED", "VISION_STOPPED",
})
_diagnostic_lock = Lock()
_diagnostic_times = deque()
_diagnostic_seen = {}


def _trace_key(daace_id):
    return hashlib.sha256(daace_id.encode()).hexdigest()[:24]


def _require_daace_vision_origin(request):
    # The canonical React checkout is hosted on the public website. Its exact
    # origin is already in the application CORS policy, but not in the login
    # origin allowlist. Scope this exception to DAACE Vision endpoints only.
    if request.headers.get("origin") == "https://disha8-2.thenitishkr.in":
        return
    require_same_origin(request)


@router.post("/api/daace/{daace_id}/vision/diagnostic/{event}", status_code=204)
def daace_vision_diagnostic(request: Request, daace_id: str, event: str):
    _require_daace_vision_origin(request)
    if event not in _DIAGNOSTIC_EVENTS or not re.fullmatch(r"daace_[0-9a-f]{40}", daace_id):
        raise HTTPException(404, "Diagnostic unavailable")
    stamp = time.monotonic()
    key = (_trace_key(daace_id), event)
    with _diagnostic_lock:
        while _diagnostic_times and _diagnostic_times[0][0] <= stamp - 120:
            _, expired = _diagnostic_times.popleft()
            _diagnostic_seen.pop(expired, None)
        if key in _diagnostic_seen:
            return Response(status_code=204)
        if len(_diagnostic_times) >= 600:
            raise HTTPException(429, "Diagnostic busy")
        _diagnostic_seen[key] = stamp
        _diagnostic_times.append((stamp, key))
    with request.app.state.engine.connect() as conn:
        instance = agentic_daace.get_daace(conn, daace_id)
    if not instance:
        raise HTTPException(404, "Diagnostic unavailable")
    # Client reports are untrusted telemetry, not payment evidence.
    _daace_vision_log.warning("DAACE_VISION_DIAGNOSTIC source=client ref=%s trace=%s event=%s",
                              instance["public_identity"], key[0], event)
    return Response(status_code=204)


@router.post("/api/daace/{daace_id}/vision/receipt")
async def daace_receipt_vision(request: Request, daace_id: str):
    trace = _trace_key(daace_id) if re.fullmatch(r"daace_[0-9a-f]{40}", daace_id) else "invalid"
    try:
        return await _daace_receipt_vision_impl(request, daace_id, trace)
    except HTTPException as exc:
        _daace_vision_log.warning("DAACE_VISION_REJECTED source=server trace=%s status=%s", trace, exc.status_code)
        raise


async def _daace_receipt_vision_impl(request: Request, daace_id: str, trace: str):
    _require_daace_vision_origin(request)
    if request.headers.get("content-type", "").split(";")[0] not in {"image/png", "image/jpeg", "image/webp"}:
        raise HTTPException(415, "Unsupported receipt format")
    expected = await run_in_threadpool(_active_daace_receipt, request, daace_id)
    _reserve_daace_vision_attempt()
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Vision observation busy")
    try:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "Receipt too large")
            data.extend(chunk)
        _daace_vision_log.warning("DAACE_VISION_FRAME_RECEIVED source=server ref=%s trace=%s", expected["public_identity"], trace)
        try:
            analysis = await run_in_threadpool(analyze_live_frame, bytes(data))
            _daace_vision_log.warning("DAACE_VISION_OCR_COMPLETED source=server ref=%s trace=%s", expected["public_identity"], trace)
        except ValueError:
            raise HTTPException(422, "Invalid receipt") from None
        except (subprocess.SubprocessError, OSError):
            raise HTTPException(503, "Vision engine unavailable") from None
    finally:
        slots.release()
    # Deadline and active-session recheck after OCR.
    await run_in_threadpool(_active_daace_receipt, request, daace_id)
    if analysis.get("sensitive_content"):
        decision = "SENSITIVE_CONTENT_REJECTED"
    elif not analysis.get("success"):
        decision = "SUCCESS_UNCONFIRMED"
    elif analysis.get("amount_minor") != expected["amount_paise"]:
        decision = "AMOUNT_UNCONFIRMED"
    elif not analysis.get("payee") or analysis["payee"].casefold() != expected["receiving_vpa"].casefold():
        decision = "RECIPIENT_UNCONFIRMED"
    elif not re.fullmatch(r"[0-9]{12}", analysis.get("reference") or ""):
        decision = "REFERENCE_UNCONFIRMED"
    else:
        decision = "VISUAL_MATCH"
    # Do not retain images, OCR text, or raw transaction references.
    _daace_vision_log.warning("DAACE_RECEIPT_VISION source=server ref=%s trace=%s decision=%s", expected["public_identity"], trace, decision)
    return {"decision": decision, "financially_verified": False,
            "checkout_changed": False, "media_retained": False}
