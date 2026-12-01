"""Opt-in, bounded UAT order allocator. Public visits never verify payment."""
import hmac
import os
import re
import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from checkout.agentic_api import event, now
from checkout.agentic_login import require_same_origin
from checkout.agentic_storage import accounts, email_test_config, daace_instances
from checkout import agentic_daace

router = APIRouter()
COOKIE = "__Host-agentic_test_session"
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
LOWER, UPPER = 100, 7000000
MAX_NEW_PER_MINUTE = 5


def requested_test_amount(request):
    value = request.query_params.get("amount_minor")
    if value is None:
        return None
    if not re.fullmatch(r"[0-9]{1,8}", value):
        raise HTTPException(422, "Unsupported test amount")
    amount = int(value)
    if amount < LOWER or amount > UPPER:
        raise HTTPException(422, "Unsupported test amount")
    return amount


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


def current_test(conn, request, token, identity, account, amount):
    owner = agentic_daace.active_owner(conn, account)
    if not owner:
        return None
    instance = agentic_daace.get_daace(conn, owner)
    if (instance and not instance["terminal"] and instance["amount_paise"] == amount and
            instance["test_session_digest"] == order_id(request, token, identity, account)):
        return instance["id"]
    return None


@router.get("/api/agenticcheckouttest")
def open_test_checkout(request: Request):
    if not auto_enabled():
        raise HTTPException(404, "Test checkout disabled")
    if os.getenv("AGENTIC_DAACE_CERTIFICATION_REQUIRED") == "1" and not getattr(request.app.state, "daace_kms_ready", False):
        raise HTTPException(503, "DAACE certificate signing is unavailable")
    amount = requested_test_amount(request)
    token = request.cookies.get(COOKIE, "")
    with request.app.state.engine.connect() as conn:
        identity, account = scope(conn)
        if not conn.scalar(select(email_test_config.c.id).where(email_test_config.c.account_id==account)):
            raise HTTPException(503, "Configure the receiving account email observer first")
        if TOKEN.fullmatch(token):
            existing = current_test(conn, request, token, identity, account, amount) if amount else None
            if existing:
                return JSONResponse({"checkout_path": "/checkout/" + existing})
    response = JSONResponse({"ready": True})
    if not TOKEN.fullmatch(token):
        response.set_cookie(COOKIE, secrets.token_urlsafe(32), max_age=1800,
            secure=True, httponly=True, samesite="lax", path="/")
    return response


@router.post("/api/agenticcheckouttest")
def allocate_test(request: Request):
    if not auto_enabled():
        raise HTTPException(404, "Test checkout disabled")
    if os.getenv("AGENTIC_DAACE_CERTIFICATION_REQUIRED") == "1" and not getattr(request.app.state, "daace_kms_ready", False):
        raise HTTPException(503, "DAACE certificate signing is unavailable")
    if request.headers.get("origin") != "https://disha8-2.thenitishkr.in":
        require_same_origin(request)
    token = request.cookies.get(COOKIE, "")
    if not TOKEN.fullmatch(token):
        raise HTTPException(403, "Open test checkout first")
    amount = requested_test_amount(request)
    if amount is None:
        raise HTTPException(422, "Amount is required")
    with request.app.state.engine.begin() as conn:
        identity, account = scope(conn, lock=True)
        cfg = conn.execute(select(email_test_config).where(email_test_config.c.id==1).with_for_update()).mappings().first()
        if not cfg or cfg["account_id"] != account:
            raise HTTPException(503, "Configure the receiving account email observer first")
        existing = current_test(conn, request, token, identity, account, amount)
        if existing:
            return {"checkout_path": "/checkout/" + existing}
        recent = conn.scalar(select(func.count()).select_from(daace_instances).where(
            daace_instances.c.account_id==account, daace_instances.c.created_at > now()-60))
        if recent >= MAX_NEW_PER_MINUTE:
            raise HTTPException(429, "Please retry shortly")
        try:
            daace = agentic_daace.create_daace(conn, merchant_id=identity, account_id=account,
                amount_paise=amount, test_session_digest=order_id(request, token, identity, account))
        except agentic_daace.ResourceBusy:
            raise HTTPException(409, "Test receiving resource is temporarily unavailable")
        except agentic_daace.CapacityExceeded:
            raise HTTPException(409, "Test collection capacity exceeded")
        event(conn, identity, "TEST_DAACE_ORDER_CREATED")
    return {"checkout_path": "/checkout/" + daace["id"]}
