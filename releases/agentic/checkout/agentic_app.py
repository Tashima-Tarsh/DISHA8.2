"""Independent Agentic Pay application entry point."""
import asyncio
import logging
import os
import re
import time
from contextlib import asynccontextmanager

from cryptography.fernet import Fernet
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from checkout.agentic_api import ORDER_ID, digest, now, router, Token, DEVICE_STATE_ONLINE, HEARTBEAT_OFFLINE_TIMEOUT, callback_outbox, dispatch_callback, require_owner
from checkout.agentic_login import configure, require_session, router as login_router
from checkout.agentic_live_vision_api import router as live_vision_router
from checkout.merchant_mailbox import merchant_mailbox_loop, router as merchant_mailbox_router
from checkout.agentic_storage import accounts, amount_reservations, initialize, make_engine, merchants, orders, expire_previous_uat_links, ensure_schema, devices, device_heartbeats, dacp_adapter_registry
from checkout.agentic_worker import N8nProvider, dispatch_next
from checkout.agentic_vision_api import router as vision_router
from checkout.agentic_test_checkout import router as test_checkout_router, auto_enabled
from checkout.agentic_owner_dashboard import router as owner_dashboard_router
from checkout.agentic_onboarding import router as onboarding_router
from checkout.merchant_auth import router as merchant_auth_router
from checkout.saas_intel_api import router as saas_intel_router
from checkout.email_test_pilot import router as email_test_router, poll_loop
from checkout.observer_api import router as observer_api_router
from checkout.observer_workers import observer_email_worker, observer_ocr_worker
from checkout import agentic_daace
from checkout.api_activity import ApiActivity
from checkout.dacp import DACP
from checkout.dacp_api import router as dacp_router
from checkout.adapter_factory import AdapterFactory, DurableExecutionWorker, create_worker

SITE = "https://disha8-2.thenitishkr.in"
log = logging.getLogger(__name__)


async def dispatch_pending(engine, provider, stopped):
    while not stopped.is_set():
        try:
            if await asyncio.to_thread(dispatch_next, engine, provider):
                continue
        except SQLAlchemyError:
            log.error("Agentic Pay dispatch storage unavailable")
        try:
            await asyncio.wait_for(stopped.wait(), timeout=1)
        except TimeoutError:
            pass


async def reap_daace_timeouts(engine, stopped):
    """Reaper: close OBSERVING DAACE instances past their observation window."""
    while not stopped.is_set():
        try:
            with engine.begin() as conn:
                agentic_daace.expire_timeouts(conn)
        except SQLAlchemyError:
            log.error("DAACE timeout reaper storage unavailable")
        try:
            await asyncio.wait_for(stopped.wait(), timeout=5)
        except TimeoutError:
            pass


def _dispatch_next_callback_sync(engine) -> bool:
    """Claim and deliver the next due callback row atomically.

    Uses PostgreSQL row-level locking with SKIP LOCKED for concurrent
    worker coordination. Returns True if a callback was processed.
    Financial verification remains independent of callback delivery.
    """
    timestamp = int(time.time())
    with engine.begin() as conn:
        row = conn.execute(
            select(callback_outbox).where(
                callback_outbox.c.delivered_at.is_(None),
                callback_outbox.c.dead_lettered_at.is_(None),
                callback_outbox.c.next_retry_at <= timestamp,
            ).order_by(callback_outbox.c.next_retry_at, callback_outbox.c.id)
            .limit(1).with_for_update(skip_locked=True)
        ).mappings().first()
        if row is None:
            return False
        delivered = dispatch_callback(conn, row, timestamp)
        daace_id = row.get("daace_id")
    # Log only after successful transaction commit; no callback payload or URL.
    if delivered is True and isinstance(daace_id, str) and re.fullmatch(r"daace_[0-9a-f]{40}", daace_id):
        log.warning("DAACE_CALLBACK_DELIVERED source=server trace=%s", digest(daace_id)[:24])
    return True


async def dispatch_callbacks_worker(engine, stopped):
    """Background worker: autonomously delivers pending merchant callbacks.

    Claims the next due callback row atomically, delivers it with bounded
    retries and exponential backoff, and dead-letters permanently failed
    deliveries. Runs continuously until stopped is set.
    """
    while not stopped.is_set():
        try:
            if await asyncio.to_thread(_dispatch_next_callback_sync, engine):
                continue
        except SQLAlchemyError:
            log.error("Callback worker storage unavailable")
        try:
            await asyncio.wait_for(stopped.wait(), timeout=1)
        except TimeoutError:
            pass


async def _execution_worker_loop(worker, engine, stopped):
    """Durable execution worker loop: polls DACP jobs and dispatches to adapters."""
    while not stopped.is_set():
        try:
            dispatched = await asyncio.to_thread(worker.poll_and_dispatch, engine)
            if dispatched:
                log.info("Execution worker dispatched %d jobs", dispatched)
        except SQLAlchemyError:
            log.error("Execution worker storage unavailable")
        except Exception as exc:
            log.error("Execution worker error: %s", exc)
        try:
            await asyncio.wait_for(stopped.wait(), timeout=worker.poll_interval)
        except TimeoutError:
            pass


@asynccontextmanager
async def lifespan(app):
    token = os.environ.get("AGENTIC_OWNER_TOKEN", "")
    if re.fullmatch(r"[A-Za-z0-9_-]{43,128}", token) is None:
        raise RuntimeError("Set AGENTIC_OWNER_TOKEN to a randomly generated secret")
    app.state.owner_token_hash = digest(token)
    account_key = os.environ.get("AGENTIC_ACCOUNT_KEY", "")
    if not account_key:
        raise RuntimeError("Set AGENTIC_ACCOUNT_KEY to a Fernet secret key")
    app.state.account_cipher = Fernet(account_key.encode())
    engine = make_engine()
    try:
        initialize(engine)
        ensure_schema(engine)
        app.state.engine = engine
        app.state.daace_kms_ready = False
        if os.getenv("AGENTIC_DAACE_CERTIFICATION_REQUIRED") == "1" or os.getenv("AGENTIC_KMS_KEY_ID"):
            await asyncio.to_thread(agentic_daace.kms_self_test)
            app.state.daace_kms_ready = True
            log.info("DAACE KMS signing and verification self-test passed")
        app.state.password_login = configure(engine, token)
        desired_vpa = os.environ.get("AGENTIC_RECEIVING_UPI", "9082843142@slc").strip().lower()
        if desired_vpa:
            try:
                with engine.begin() as conn:
                    existing = conn.scalar(select(accounts.c.id).where(accounts.c.vpa == desired_vpa).limit(1))
                    if not existing:
                        target_id = conn.scalar(
                            select(accounts.c.id)
                            .where(accounts.c.vpa.in_(("superadmin@upi", "fixture@example", "nitish@thenitishkr.in")))
                            .limit(1)
                        )
                        if target_id:
                            conn.execute(
                                accounts.update().where(accounts.c.id == target_id).values(vpa=desired_vpa)
                            )
            except Exception as e:
                log.warning("VPA update skipped: %s", e)
        cutoff = os.environ.get("AGENTIC_TEST_EXPIRE_BEFORE", "")
        if cutoff:
            merchant_id = os.environ.get("AGENTIC_LOGIN_MERCHANT_ID", "")
            if re.fullmatch(r"[0-9a-f]{32}", merchant_id) and re.fullmatch(r"[0-9]{10}", cutoff) and 0 < int(cutoff) <= now():
                count = expire_previous_uat_links(engine, merchant_id=merchant_id, cutoff=int(cutoff), timestamp=now())
                log.info("UAT historical checkout expiry applied: %s open links closed", count)
            else:
                log.error("Invalid UAT historical checkout expiry configuration; no links changed")
        webhook = os.environ.get("AGENTIC_N8N_WEBHOOK")
        dispatch_token = os.environ.get("AGENTIC_N8N_TOKEN")
        if bool(webhook) != bool(dispatch_token):
            raise RuntimeError("Configure the n8n webhook and token together")
        stopped = asyncio.Event()
        task = None
        if webhook:
            task = asyncio.create_task(
                dispatch_pending(engine, N8nProvider(webhook, dispatch_token), stopped)
            )
        # Initialize DACP adapter control plane
        app.state.dacp = DACP(engine)
        # Initialize adapter factory and durable execution worker
        app.state.adapter_factory = AdapterFactory(app.state.dacp)
        app.state.execution_worker = DurableExecutionWorker(
            app.state.dacp, app.state.adapter_factory
        )
        # Crash recovery: reclaim jobs stuck in RUNNING state from a previous
        # crashed worker instance
        try:
            recovered = app.state.execution_worker.recover_crashed_jobs(engine)
            if recovered:
                log.info("Crash recovery reclaimed %d stuck execution jobs", recovered)
        except SQLAlchemyError:
            log.error("Crash recovery storage unavailable")
        with engine.begin() as conn:
            for adapter_name in ("paperclip", "openclaw", "mobilerun", "agency_agents", "hermes_agent", "open_autoglm"):
                existing = conn.execute(
                    select(dacp_adapter_registry).where(
                        dacp_adapter_registry.c.adapter_name == adapter_name
                    )
                ).mappings().first()
                if existing is None:
                    conn.execute(
                        dacp_adapter_registry.insert().values(
                            adapter_name=adapter_name,
                            display_name=adapter_name.replace("_", "-").title(),
                            framework=adapter_name,
                            purpose="Adapter integration",
                            state="NOT_CONFIGURED",
                            configured=False,
                            upstream_cloned=False,
                            boundary_mode="Pinned Adapter",
                            license_reviewed=False,
                            created_at=now(),
                            updated_at=now(),
                        )
                    )
        log.info(
            "Optional adapters hermes_agent and open_autoglm are DISABLED in production. "
            "Set AGENTIC_ENABLE_OPTIONAL_ADAPTERS=1 after contract tests, "
            "license review, and security evaluation to enable."
        )
        email_task = asyncio.create_task(poll_loop(app, stopped))
        merchant_mailbox_task = asyncio.create_task(merchant_mailbox_loop(app, stopped))
        observer_email_task = asyncio.create_task(observer_email_worker(app, stopped))
        observer_ocr_task = asyncio.create_task(observer_ocr_worker(app, stopped))
        reaper_task = asyncio.create_task(reap_daace_timeouts(engine, stopped))
        worker_task = asyncio.create_task(
            _execution_worker_loop(app.state.execution_worker, engine, stopped)
        )
        callback_worker_task = asyncio.create_task(
            dispatch_callbacks_worker(engine, stopped)
        )
        try:
            yield
        finally:
            stopped.set()
            await merchant_mailbox_task
            await email_task
            await observer_email_task
            await observer_ocr_task
            await reaper_task
            await worker_task
            await callback_worker_task
            if task is not None:
                await task
    finally:
        engine.dispose()


app = FastAPI(title="Agentic Pay", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://disha8-2.thenitishkr.in",
        "https://merchant.disha8-2.thenitishkr.in",
        "https://superadmin.disha8-2.thenitishkr.in",
        "https://checkout.disha8-2.thenitishkr.in",
        "https://status.disha8-2.thenitishkr.in",
        "http://localhost:3000",
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
app.include_router(login_router)
app.include_router(vision_router)
app.include_router(live_vision_router)
app.include_router(test_checkout_router)
app.include_router(owner_dashboard_router)
app.include_router(onboarding_router)
app.include_router(merchant_auth_router)
app.include_router(merchant_mailbox_router)
app.include_router(saas_intel_router)
app.include_router(email_test_router)
app.include_router(observer_api_router)
app.include_router(dacp_router)
app.state.api_activity = ApiActivity()


@app.middleware("http")
async def measure_api_activity(request, call_next):
    started = time.monotonic()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        template = getattr(request.scope.get("route"), "path", None)
        if template and request.method not in ("OPTIONS", "HEAD"):
            try:
                request.app.state.api_activity.record(template, status, (time.monotonic() - started) * 1000)
            except Exception:
                log.warning("API activity counter unavailable")


@app.exception_handler(RequestValidationError)
async def validation_error(request, error):
    return JSONResponse({"detail": "Invalid request input"}, status_code=422)


@app.exception_handler(SQLAlchemyError)
async def database_error(request, error):
    return JSONResponse({"detail": "Storage unavailable"}, status_code=503)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.update({
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    })
    if request.url.path.startswith("/checkout/"):
        response.headers["Permissions-Policy"] = "display-capture=(self), camera=(), microphone=()"
    if request.url.path == "/research/vision-uat":
        response.headers["Content-Security-Policy"] = "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; media-src 'self' blob:; connect-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        response.headers["Permissions-Policy"] = "display-capture=(self), camera=(), microphone=()"
    return response


@app.get("/healthz")
def health(request: Request):
    with request.app.state.engine.connect() as conn:
        conn.execute(select(merchants.c.id).limit(1))
    return {"ok": True, "verification": "PENDING", "daace_kms_ready": bool(getattr(request.app.state, "daace_kms_ready", False))}


@app.get("/api/callback/health")
def callback_health(request: Request):
    """Callback worker operational health status.

    Reports pending and dead-lettered callback counts. Financial
    verification is independent of callback delivery state.
    """
    with request.app.state.engine.connect() as conn:
        pending = conn.scalar(
            select(func.count()).select_from(callback_outbox).where(
                callback_outbox.c.delivered_at.is_(None),
                callback_outbox.c.dead_lettered_at.is_(None),
            )
        )
        dead_lettered = conn.scalar(
            select(func.count()).select_from(callback_outbox).where(
                callback_outbox.c.dead_lettered_at.is_not(None),
            )
        )
        delivered = conn.scalar(
            select(func.count()).select_from(callback_outbox).where(
                callback_outbox.c.delivered_at.is_not(None),
            )
        )
    return {
        "pending": int(pending or 0),
        "delivered": int(delivered or 0),
        "dead_lettered": int(dead_lettered or 0),
    }


# Only the original React website serves user-facing pages.
@app.get("/")
def home(request: Request):
    paths = {
        "superadmin.disha8-2.thenitishkr.in": "/superadmin-login",
        "merchant.disha8-2.thenitishkr.in": "/merchant-login",
        "checkout.disha8-2.thenitishkr.in": "/agenticcheckouttest",
    }
    return RedirectResponse(SITE + paths.get(request.url.hostname, "/"))

@app.get("/admin")
@app.get("/admin/")
@app.get("/owner")
@app.get("/owner-dashboard")
@app.get("/superadmin-login")
def legacy_admin():
    return RedirectResponse(SITE + "/superadmin-login")

@app.get("/merchant")
@app.get("/merchant-portal")
@app.get("/merchant-login")
@app.get("/login")
def legacy_merchant():
    return RedirectResponse(SITE + "/merchant-login")

@app.get("/sign-up")
def merchant_signup_entry(request: Request):
    if request.url.hostname != "merchant.disha8-2.thenitishkr.in":
        raise HTTPException(404, "Not Found")
    return RedirectResponse(SITE + "/merchant-login?signup=1")

@app.get("/agents")
@app.get("/agent-portal")
def legacy_agents():
    return RedirectResponse(SITE + "/agent-portal")

@app.get("/checkout")
def checkout_entry():
    return RedirectResponse(SITE + "/agenticcheckouttest")

@app.get("/checkout/{order_id}/diagnostics")
@app.get("/checkout/{order_id}")
def checkout(order_id: str):
    if not ORDER_ID.fullmatch(order_id) and not re.fullmatch(r"daace_[0-9a-f]{40}", order_id):
        raise HTTPException(404, "Order not found")
    return RedirectResponse(SITE + "/checkout/" + order_id)

@app.get("/receipt/{order_id}")
def receipt(order_id: str):
    if not ORDER_ID.fullmatch(order_id):
        raise HTTPException(404, "Order not found")
    return RedirectResponse(SITE + "/receipt/" + order_id)

@app.get("/agenticcheckouttest")
def public_test_checkout(request: Request):
    if auto_enabled():
        return RedirectResponse(SITE + "/agenticcheckouttest", status_code=303)
    # Operator opts in by selecting an already allocated, authorized test order.
    # Public GET never creates an order, consumes an amount, or changes payment state.
    order_id = os.environ.get("AGENTIC_TEST_ORDER_ID", "")
    amount = os.environ.get("AGENTIC_TEST_AMOUNT_MINOR", "100")
    if not re.fullmatch(r"1[0-9]{2}", amount) or not ORDER_ID.fullmatch(order_id):
        raise HTTPException(404, "Test checkout not configured")
    with request.app.state.engine.connect() as conn:
        order = conn.execute(
            select(orders.c.status, orders.c.expires, amount_reservations.c.payable_minor)
            .join(amount_reservations, (amount_reservations.c.order_id == orders.c.id)
                  & (amount_reservations.c.account_id == orders.c.account_id))
            .where(orders.c.id == order_id)
        ).mappings().first()
    if order is None or order["payable_minor"] != int(amount):
        raise HTTPException(404, "Test checkout unavailable")
    if order["status"] != "AWAITING_PAYMENT" or order["expires"] <= now():
        raise HTTPException(410, "Test checkout expired or already submitted")
    return RedirectResponse(SITE + f"/checkout/{order_id}", status_code=303)


@app.get("/android/workspace")
def android_workspace():
    return RedirectResponse(SITE + "/owner-dashboard")


@app.get("/api/android/workspace/status")
def android_workspace_status(request: Request, authorization: Token = None):
    require_owner(request, authorization)
    # Try session-based merchant identity first
    try:
        login = require_session(request)
        identity = login.merchant_id
    except HTTPException:
        identity = None
    now_ts = now()
    with request.app.state.engine.connect() as conn:
        if identity is not None:
            row = conn.execute(
                select(devices).where(devices.c.merchant_id == identity).order_by(devices.c.created.desc())
            ).mappings().first()
        else:
            row = conn.execute(
                select(devices).order_by(devices.c.created.desc())
            ).mappings().first()
        if row is None:
            return {"connected": False, "state": "ENROLLMENT_PENDING",
                    "device_id": None, "financially_verified": False}
        state = row["state"]
        if state == DEVICE_STATE_ONLINE:
            hb = row["last_heartbeat"]
            if hb is None or now_ts - hb > HEARTBEAT_OFFLINE_TIMEOUT:
                state = DEVICE_STATE_OFFLINE
        return {"connected": state == DEVICE_STATE_ONLINE, "state": state,
                "device_id": row["device_id"], "financially_verified": False,
                "last_heartbeat": row["last_heartbeat"], "app_version": row["app_version"],
                "merchant_id": row["merchant_id"], "agent_id": row["agent_id"]}
