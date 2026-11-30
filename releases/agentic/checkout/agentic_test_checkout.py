"""Opt-in, bounded UAT order allocator. Public visits never verify payment."""
import hmac
import os
import re
import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from checkout.agentic_api import CHECKOUT_TTL_SECONDS, event, now, unused_payable
from checkout.agentic_login import require_same_origin
from checkout.agentic_storage import accounts, amount_reservations, orders, shared_test_orders, email_test_config, email_test_orders

router = APIRouter()
COOKIE = "__Host-agentic_test_session"
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
LOWER, UPPER = 100, 199
MAX_NEW_PER_MINUTE = 5
TEST_AMOUNTS_MINOR = frozenset({100, 10000, 20000, 40000, 50000, 100000, 150000, 200000})


def requested_test_amount(request):
    value = request.query_params.get("amount_minor")
    if value is None:
        return None
    if not re.fullmatch(r"[0-9]{1,6}", value) or int(value) not in TEST_AMOUNTS_MINOR:
        raise HTTPException(422, "Unsupported test amount")
    return int(value)


def auto_enabled():
    return os.getenv("AGENTIC_TEST_AUTO") == "1"


def scope(conn, *, lock=False):
    cfg = conn.execute(select(email_test_config).where(email_test_config.c.id == 1)).mappings().first()
    if cfg:
        q = select(accounts.c.id, accounts.c.merchant_id).where(accounts.c.id == cfg['account_id'])
        row = conn.execute(q.with_for_update() if lock else q).first()
        if row is None:
            raise HTTPException(503, 'Configured test account unavailable')
        return row.merchant_id, row.id
    identity = os.getenv("AGENTIC_TEST_MERCHANT_ID", "").strip() or os.getenv("AGENTIC_LOGIN_MERCHANT_ID", "").strip()
    if not re.fullmatch(r"[0-9a-f]{32}", identity):
        raise HTTPException(503, "Test checkout not configured")
    query = select(accounts.c.id).where(accounts.c.merchant_id == identity).order_by(accounts.c.id).limit(2)
    ids = list(conn.scalars(query.with_for_update() if lock else query))
    if len(ids) != 1:
        raise HTTPException(503, "Test checkout requires one registered account")
    return identity, ids[0]


def order_id(request, token, identity, account):
    # Secret-derived identifier binds a browser session to one account.
    return hmac.new(request.app.state.owner_token_hash.encode(),
        ("test-checkout:" + identity + ":" + account + ":" + token).encode(), "sha256").hexdigest()[:48]


def active(row, timestamp):
    return row is not None and row["status"] == "AWAITING_PAYMENT" and row["expires"] > timestamp


def existing(conn, identity, account, oid):
    return conn.execute(select(orders).where(orders.c.id == oid,
        orders.c.merchant_id == identity, orders.c.account_id == account)).mappings().first()


@router.get("/api/agenticcheckouttest")
def open_test_checkout(request: Request):
    if not auto_enabled():
        raise HTTPException(404, "Test checkout disabled")
    requested = requested_test_amount(request)
    token = request.cookies.get(COOKIE, "")
    with request.app.state.engine.connect() as conn:
        identity, account = scope(conn)
        if TOKEN.fullmatch(token):
            oid = order_id(request, token, identity, account)
            row = existing(conn, identity, account, oid)
            if active(row, now()) and (requested is None or row["amount_minor"] == requested):
                return JSONResponse({"checkout_path": "/checkout/" + oid})
            # Preserve the session through retries before allocation.
            if row is not None:
                token = ""
    response = JSONResponse({"ready": True})
    if not TOKEN.fullmatch(token):
        response.set_cookie(COOKIE, secrets.token_urlsafe(32), max_age=1800,
            secure=True, httponly=True, samesite="lax", path="/")
    return response


@router.post("/api/agenticcheckouttest")
def allocate_test(request: Request):
    if not auto_enabled():
        raise HTTPException(404, "Test checkout disabled")
    origin = request.headers.get("origin")
    if origin != "https://disha8-2.thenitishkr.in":
        require_same_origin(request)
    token = request.cookies.get(COOKIE, "")
    if not TOKEN.fullmatch(token):
        raise HTTPException(403, "Open test checkout first")
    requested = requested_test_amount(request)
    timestamp = now()
    with request.app.state.engine.begin() as conn:
        identity, account = scope(conn, lock=True)
        oid = order_id(request, token, identity, account)
        row = existing(conn, identity, account, oid)
        if row is not None:
            if not active(row, timestamp):
                raise HTTPException(410, "Open test checkout again")
            if requested is not None and row["amount_minor"] != requested:
                raise HTTPException(409, "Open the selected amount checkout again")
            return {"checkout_path": "/checkout/" + oid}
        recent = conn.scalar(select(func.count()).select_from(orders).where(
            orders.c.account_id == account, orders.c.created > timestamp - 60))
        if recent >= MAX_NEW_PER_MINUTE:
            raise HTTPException(429, "Please retry shortly")
        cfg = conn.execute(select(email_test_config).where(email_test_config.c.id == 1).with_for_update()).mappings().first()
        if cfg and cfg["account_id"] != account:
            raise HTTPException(409, "Test configuration changed; retry")
        if requested is not None and requested != 100 and not cfg:
            raise HTTPException(409, "Additional amounts require the configured email test account")
        shared = bool(cfg) or os.getenv("AGENTIC_TEST_SHARED_AMOUNT", "1") == "1"
        if shared:
            configured = os.getenv("AGENTIC_TEST_AMOUNT_MINOR", "100")
            if configured != "100":
                raise HTTPException(503, "Test amount configuration invalid")
            payable = requested if cfg and requested is not None else int(configured)
        else:
            payable = unused_payable(conn, account, LOWER, UPPER, ascending=True)
            if payable is None:
                raise HTTPException(409, "Test amount pool exhausted")
        conn.execute(orders.insert().values(id=oid, merchant_id=identity, account_id=account,
            amount_minor=payable, created=timestamp, expires=timestamp+CHECKOUT_TTL_SECONDS, status="AWAITING_PAYMENT"))
        if shared:
            # Repeat amounts never consume financial settlement evidence; email observations require exact order references.
            # The regular allocator also excludes unreserved historical order amounts.
            conn.execute(shared_test_orders.insert().values(order_id=oid))
        else:
            conn.execute(amount_reservations.insert().values(order_id=oid, account_id=account, payable_minor=payable))
        if cfg:
            conn.execute(email_test_orders.insert().values(order_id=oid,account_id=account,config_version=cfg["version"]))
        event(conn, identity, "TEST_SHARED_ORDER_CREATED" if shared else "TEST_ORDER_CREATED")
    return {"checkout_path": "/checkout/" + oid}
