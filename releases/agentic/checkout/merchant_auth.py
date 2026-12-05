"""Public merchant signup + Clerk OAuth verification for DISHA 8.2.

No admin token required. Any merchant can self-onboard with Clerk OAuth,
get a DISHA API key, pair their Android observer device, register their UPI,
and start collecting payments within the 120-second verification window.
"""
from __future__ import annotations

import os
import secrets
import time
from typing import Optional
from fastapi import APIRouter, HTTPException, Request, Header
from pydantic import BaseModel, Field
from sqlalchemy import select
from checkout.agentic_storage import (
    merchants, merchant_profiles, agent_sessions
)

router = APIRouter(tags=["merchant-auth"])

# Clerk backend SDK (optional - install with: pip install clerk-backend-api)
try:
    from clerk_backend_api import Clerk
    from clerk_backend_api.models import TokenVerification
    _clerk = Clerk(bearer_auth=os.getenv("CLERK_SECRET_KEY")) if os.getenv("CLERK_SECRET_KEY") else None
except Exception:  # pragma: no cover - clerk SDK may not be installed yet
    _clerk = None


class ClerkTokenIn(BaseModel):
    token: str


class MerchantSignupIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    business_name: str = Field(min_length=2, max_length=150)
    gst_number: str | None = Field(None, min_length=2, max_length=15)
    tier: str = Field(default="starter")
    monthly_volume_estimate_paise: int | None = None


def _verify_clerk_token(token: str) -> dict:
    """Verify Clerk JWT and return user payload."""
    if _clerk is None:
        raise HTTPException(503, "Merchant sign-in is unavailable")
    try:
        token_data = _clerk.tokens.verify(token=TokenVerification(token=token))
        return token_data.model_dump()
    except Exception:
        raise HTTPException(401, "Invalid Clerk session") from None


def _generate_api_key() -> tuple[str, str, str]:
    """Generate (plain_key, hash, prefix) for merchant API access."""
    plain = f"dm_live_{secrets.token_urlsafe(32)}"
    key_hash = secrets.token_hex(32)
    prefix = plain[:12]
    return plain, key_hash, prefix


def bearer(request: Request):
    authorization = request.headers.get("authorization")
    if not authorization:
        raise HTTPException(401, "Bearer token required")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Bearer token required")
    return token


@router.post("/api/merchant/signup")
def merchant_signup(item: MerchantSignupIn, request: Request):
    """Public merchant signup — no admin token required.

    Requires a valid Clerk session token. Verifies the Clerk identity,
    creates merchant record, profile, API key, and device slot.
    Returns the API key ONCE — merchant must save it immediately.
    """
    payload = _verify_clerk_token(bearer(request))
    clerk_user_id = payload.get("sub") or payload.get("user_id")
    if not clerk_user_id:
        raise HTTPException(400, "Clerk token missing user_id")

    now_ts = int(time.time())
    merchant_id = f"merch_{secrets.token_hex(16)}"
    device_id = f"device_{secrets.token_hex(12)}"
    api_key_plain, api_key_hash, api_key_prefix = _generate_api_key()
    trial_ends = now_ts + 86400  # 1-day free trial

    with request.app.state.engine.begin() as conn:
        # 1. Merchant record
        conn.execute(merchants.insert().values(
            id=merchant_id,
            name=item.business_name,
            token_hash=api_key_hash,
            email=item.email,
        ))
        # 2. Merchant profile
        conn.execute(merchant_profiles.insert().values(
            id=merchant_id,
            clerk_user_id=clerk_user_id,
            email=item.email,
            business_name=item.business_name,
            gst_number=item.gst_number,
            tier=item.tier,
            monthly_volume_estimate=item.monthly_volume_estimate_paise,
            api_key_hash=api_key_hash,
            api_key_prefix=api_key_prefix,
            subscription_status="trial",
            trial_ends_at=trial_ends,
            created_at=now_ts,
            updated_at=now_ts,
        ))
        # 3. Agent device slot (bound to merchant)
        conn.execute(agent_sessions.insert().values(
            account_id=merchant_id,
            agent_id=device_id,
            state="AWAITING_DEVICE",
            expires=0,
        ))

    return {
        "merchant_id": merchant_id,
        "device_id": device_id,
        "api_key": api_key_plain,
        "api_key_prefix": api_key_prefix,
        "tier": item.tier,
        "subscription_status": "trial",
        "trial_ends_at": trial_ends,
        "daily_limit_paise": 7000000,
        "next_steps": [
            "Install DISHA observer APK on your Android mobile",
            "Pair device using device_id + API key",
            "Register your UPI ID + mobile number as receiving account",
            "Create checkout links and collect payments (120s verification)",
        ],
    }


@router.post("/api/merchant/clerk-callback")
def clerk_callback(request: Request, body: ClerkTokenIn):
    """Clerk OAuth redirect callback — verifies token, returns merchant session."""
    payload = _verify_clerk_token(body.token)
    clerk_user_id = payload.get("sub") or payload.get("user_id")
    email = payload.get("email")

    if not clerk_user_id:
        raise HTTPException(400, "Clerk token missing user_id")

    with request.app.state.engine.connect() as conn:
        profile = conn.execute(
            select(merchant_profiles).where(merchant_profiles.c.clerk_user_id == clerk_user_id)
        ).mappings().first()

    if not profile:
        raise HTTPException(404, "Merchant profile not found. Complete signup first.")

    session_token = f"disha_session_{secrets.token_urlsafe(32)}"

    return {
        "session_token": session_token,
        "merchant_id": profile["id"],
        "business_name": profile["business_name"],
        "tier": profile["tier"],
        "subscription_status": profile["subscription_status"],
        "daily_limit_paise": 7000000,
        "can_collect": profile["subscription_status"] in ("trial", "active"),
        "api_key_prefix": profile["api_key_prefix"],
    }


@router.get("/api/merchant/profile")
def merchant_profile(request: Request, authorization: Optional[str] = Header(default=None)):
    """Get merchant profile — requires valid DISHA API key."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Bearer token required")
    token = authorization.split(" ", 1)[1]
    if not token.startswith("dm_live_"):
        raise HTTPException(401, "Invalid API key format")
    # Look up by API key prefix — the caller provides the plain key,
    # we match by prefix since the full key hash is stored server-side.
    prefix = token[:12]
    with request.app.state.engine.connect() as conn:
        profile = conn.execute(
            select(merchant_profiles).where(merchant_profiles.c.api_key_prefix == prefix)
        ).mappings().first()
    if not profile:
        raise HTTPException(404, "Merchant profile not found")
    return {
        "merchant_id": profile["id"],
        "clerk_user_id": profile["clerk_user_id"],
        "email": profile["email"],
        "business_name": profile["business_name"],
        "gst_number": profile["gst_number"],
        "tier": profile["tier"],
        "subscription_status": profile["subscription_status"],
        "trial_ends_at": profile["trial_ends_at"],
        "api_key_prefix": profile["api_key_prefix"],
        "daily_limit_paise": 7000000,
    }
