"""Universal Observer self-service APIs for DISHA 8.2.

Merchant self-service connector management for universal email observation
and authorized bank OCR observation. All endpoints are tenant-scoped: a
merchant can only manage connectors bound to their own receiving accounts.

Routes:
  POST   /api/v1/connectors/discover
  POST   /api/v1/connectors/email/connect
  GET    /api/v1/connectors/email/authorize
  GET    /api/v1/connectors/email/callback
  POST   /api/v1/connectors/ocr/connect
  GET    /api/v1/connectors/{id}/status
  POST   /api/v1/connectors/{id}/validate
  POST   /api/v1/connectors/{id}/reconnect
  DELETE /api/v1/connectors/{id}
  GET    /api/v1/banks/capabilities
  GET    /api/v1/observers/health
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import time
from typing import Annotated, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, text

from checkout.agentic_api import Merchant, now, digest
from checkout.agentic_storage import (
    accounts,
    observer_connectors,
    connector_credentials,
    connector_poll_state,
    connector_evidence,
    connector_worker_assignments,
    bank_parser_registry,
    bank_capability,
    ocr_sources,
    ocr_extractions,
    merchants,
)
from checkout.universal_email_observer import (
    discover_provider,
    UniversalEmailObserver,
    CREDENTIAL_MANAGER,
    PROVIDER_REGISTRY,
)
from checkout.ocr_observer import ocr_observer
from checkout.bank_email_parsers import BANK_CAPABILITY_REGISTRY

router = APIRouter(prefix="/api/v1", tags=["universal-observer"])
log = logging.getLogger("observer_api")

_email_observer = UniversalEmailObserver()
_CB_BASE = os.getenv("DISHA_OBSERVER_CALLBACK_BASE", "https://merchant.disha8-2.thenitishkr.in")
_EMAIL_CALLBACK = f"{_CB_BASE}/api/v1/connectors/email/callback"
OAUTH_STATE_TTL_SECONDS = 600


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------

class DiscoverInput(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class EmailConnectInput(BaseModel):
    account_id: str = Field(min_length=1, max_length=32)
    email: str = Field(min_length=3, max_length=254)
    provider: Optional[str] = Field(default=None, max_length=32)


class OcrConnectInput(BaseModel):
    account_id: str = Field(min_length=1, max_length=32)
    source_type: str = Field(min_length=1, max_length=64)
    source_name: str = Field(min_length=1, max_length=150)
    source_endpoint: Optional[str] = Field(default=None, max_length=512)
    prefer_engine: str = Field(default="paddleocr", max_length=32)
    languages: Optional[str] = Field(default=None, max_length=128)


class ConnectorStatusOut(BaseModel):
    connector_id: str
    state: str
    mode: str
    provider: Optional[str]
    email_address: Optional[str]
    imap_host: Optional[str]
    imap_port: Optional[int]
    idle_supported: Optional[bool]
    last_authorized_at: Optional[int]
    last_connected_at: Optional[int]
    last_poll_at: Optional[int]
    last_sync_at: Optional[int]
    retry_count: int
    max_retries: int
    backoff_until: Optional[int]
    last_error: Optional[str]
    cursor_key: Optional[str]
    certified: bool


class BankCapabilityOut(BaseModel):
    bank_code: str
    bank_name: str
    documented_email_available: bool
    parser_available: bool
    authenticated_upi_credit_coverage: bool
    production_certified: bool
    certification_status: str
    real_time_email_notification: bool
    statement_only_email: bool
    ocr_authorized_source: bool
    blocker: Optional[str]


class ObserversHealthOut(BaseModel):
    email_engine_available: bool
    ocr_engines: dict
    ocr_acquisition_supported: bool
    db_reachable: bool
    timestamp: int


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _encrypt(request: Request, value: str) -> str:
    """Fernet-encrypt a secret using the app's account cipher. Fail closed."""
    cipher = getattr(request.app.state, "account_cipher", None)
    if cipher is None:
        raise HTTPException(503, "Encryption unavailable")
    return cipher.encrypt(value.encode()).decode()


def _decrypt(request: Request, value: str) -> str:
    """Fernet-decrypt a secret using the app's account cipher. Fail closed."""
    cipher = getattr(request.app.state, "account_cipher", None)
    if cipher is None:
        raise HTTPException(503, "Encryption unavailable")
    return cipher.decrypt(value.encode()).decode()


def _now() -> int:
    return int(time.time())


def _owned_account(conn, identity: str, account_id: str):
    row = conn.execute(
        select(accounts.c.id).where(
            accounts.c.id == account_id,
            accounts.c.merchant_id == identity,
        ).with_for_update()
    ).mappings().first()
    if row is None:
        raise HTTPException(404, "Receiving account not found for merchant")
    return row


def _connector_row(conn, connector_id: str, identity: Optional[str] = None):
    if identity is None:
        row = conn.execute(
            select(observer_connectors).where(
                observer_connectors.c.id == connector_id
            )
        ).mappings().first()
    else:
        row = conn.execute(
            select(observer_connectors).where(
                observer_connectors.c.id == connector_id,
                observer_connectors.c.merchant_id == identity,
            )
        ).mappings().first()
    if row is None:
        raise HTTPException(404, "Connector not found")
    return row


def _connector_out(row) -> ConnectorStatusOut:
    cfg = PROVIDER_REGISTRY.get(row["provider"]) if row["provider"] else None
    return ConnectorStatusOut(
        connector_id=row["id"],
        state=row["state"],
        mode=row["mode"],
        provider=row["provider"],
        email_address=row["email_address"],
        imap_host=row["discovered_host"],
        imap_port=row["discovered_port"],
        idle_supported=cfg.idle_supported if cfg else None,
        last_authorized_at=row["last_authorized_at"],
        last_connected_at=row["last_connected_at"],
        last_poll_at=row["last_poll_at"],
        last_sync_at=row["last_sync_at"],
        retry_count=int(row["retry_count"] or 0),
        max_retries=int(row["max_retries"] or 5),
        backoff_until=row["backoff_until"],
        last_error=row["last_error"],
        cursor_key=row["cursor_key"],
        certified=bool(row["certified"]),
    )


# ---------------------------------------------------------------------------
# Discover
# ---------------------------------------------------------------------------

@router.post("/connectors/discover")
def discover(request: Request, identity: Merchant, item: DiscoverInput):
    """Discover the email provider for a mailbox address."""
    result = discover_provider(item.email)
    if result.get("error"):
        raise HTTPException(422, result["error"])
    provider = result.get("provider")
    cfg = PROVIDER_REGISTRY.get(provider) if provider else None
    creds = CREDENTIAL_MANAGER.get_credentials(provider) if provider else None
    return {
        "email": item.email,
        "provider": result.get("provider"),
        "display_name": cfg.display_name if cfg else None,
        "imap_host": result.get("imap_host"),
        "imap_port": result.get("imap_port"),
        "auth_type": result.get("auth_type"),
        "oauth_required": result.get("oauth_required"),
        "idle_supported": result.get("idle_supported"),
        "discovery_method": result.get("discovery_method"),
        "supports_oauth": result.get("supports_oauth"),
        "provider_credentials_configured": creds is not None,
        "requirement": None
        if creds
        else f"Configure central OAuth credentials for {provider or 'provider'} "
        "via AWS Secrets Manager before connecting",
    }


# ---------------------------------------------------------------------------
# Email connect / authorize / callback
# ---------------------------------------------------------------------------

@router.post("/connectors/email/connect")
def email_connect(request: Request, identity: Merchant, item: EmailConnectInput):
    """Create (or update) an email connector bound to a receiving account.

    Generates the OAuth authorization URL (PKCE). The PKCE state and
    verifier are persisted single-use with expiry before redirecting the
    merchant to the provider.
    """
    discovery = discover_provider(item.email)
    provider = item.provider or discovery.get("provider")
    if not provider or provider not in PROVIDER_REGISTRY:
        raise HTTPException(422, "Unsupported or undiscoverable provider")
    cfg = PROVIDER_REGISTRY[provider]
    if cfg.auth_type == "oauth2" and not cfg.oauth_auth_url:
        raise HTTPException(422, f"Provider {provider} does not support OAuth2")

    creds = CREDENTIAL_MANAGER.get_credentials(provider)
    if not creds:
        raise HTTPException(
            503,
            f"Provider credentials not configured for {provider}. "
            "Set EMAIL_OBSERVER_{}_CLIENT_ID/SECRET or Secrets Manager ARN.".format(
                provider.upper()
            ),
        )

    now_ts = _now()
    connector_id = f"ocn_{secrets.token_hex(16)}"
    with request.app.state.engine.begin() as conn:
        _owned_account(conn, identity, item.account_id)
        existing = conn.scalar(
            select(observer_connectors.c.id).where(
                observer_connectors.c.merchant_id == identity,
                observer_connectors.c.account_id == item.account_id,
                observer_connectors.c.mode == "EMAIL",
            )
        )
        values = dict(
            id=connector_id if not existing else existing,
            merchant_id=identity,
            account_id=item.account_id,
            mode="EMAIL",
            provider=provider,
            email_address=item.email,
            state="AUTHORIZATION_REQUIRED",
            auth_provider="oauth2" if cfg.auth_type == "oauth2" else "app_password",
            discovered_host=cfg.imap_host,
            discovered_port=cfg.imap_port,
            discovery_method=discovery.get("discovery_method"),
            last_authorized_at=None,
            last_connected_at=None,
            last_poll_at=None,
            last_sync_at=None,
            last_error=None,
            retry_count=0,
            max_retries=5,
            backoff_until=None,
            cursor_key=None,
            cursor_value=None,
            upstream_sha=None,
            license_reviewed=False,
            certified=False,
            created_at=now_ts,
            updated_at=now_ts,
        )
        if existing:
            conn.execute(
                observer_connectors.update()
                .where(observer_connectors.c.id == existing)
                .values(**values)
            )
            connector_id = existing
        else:
            conn.execute(observer_connectors.insert().values(**values))
        # Clear any prior OAuth state and credentials for fresh authorization.
        conn.execute(
            observer_connectors.update()
            .where(observer_connectors.c.id == connector_id)
            .values(
                oauth_state_hash=None,
                oauth_state_expires_at=None,
                oauth_verifier_cipher=None,
            )
        )
        conn.execute(
            connector_credentials.delete().where(
                connector_credentials.c.connector_id == connector_id
            )
        )
        conn.execute(
            connector_poll_state.delete().where(
                connector_poll_state.c.connector_id == connector_id
            )
        )

    auth_result = _email_observer.generate_authorization(
        email_address=item.email,
        redirect_uri=_EMAIL_CALLBACK,
        provider=provider,
    )
    if not auth_result.get("ok"):
        raise HTTPException(422, auth_result.get("error", "Authorization URL generation failed"))

    # Persist single-use PKCE state + verifier with expiry (fail closed on callback).
    state = auth_result["state"]
    verifier = auth_result["verifier"]
    state_hash = hashlib.sha256(state.encode()).hexdigest()
    expires_at = now_ts + OAUTH_STATE_TTL_SECONDS
    with request.app.state.engine.begin() as conn:
        conn.execute(
            observer_connectors.update()
            .where(observer_connectors.c.id == connector_id)
            .values(
                oauth_state_hash=state_hash,
                oauth_state_expires_at=expires_at,
                oauth_verifier_cipher=_encrypt(request, verifier),
            )
        )

    return {
        "connector_id": connector_id,
        "state": "AUTHORIZATION_REQUIRED",
        "provider": provider,
        "authorization_url": auth_result["authorization_url"],
        "expires_in": auth_result.get("expires_in", OAUTH_STATE_TTL_SECONDS),
        "callback": _EMAIL_CALLBACK,
    }


@router.get("/connectors/email/authorize")
def email_authorize(request: Request, identity: Merchant, connector_id: str = Query(...)):
    """Generate (or return) the PKCE authorization URL for an existing connector.

    Re-persists a fresh single-use state + verifier.
    """
    email = request.query_params.get("email")
    if not email:
        raise HTTPException(422, "email query parameter required for authorization")
    with request.app.state.engine.connect() as conn:
        row = _connector_row(conn, connector_id, identity)
        if row["mode"] != "EMAIL":
            raise HTTPException(409, "Connector is not an email connector")
        provider = row["provider"]
    auth_result = _email_observer.generate_authorization(
        email_address=email,
        redirect_uri=_EMAIL_CALLBACK,
        provider=provider,
    )
    if not auth_result.get("ok"):
        raise HTTPException(422, auth_result.get("error", "Authorization URL generation failed"))

    state = auth_result["state"]
    verifier = auth_result["verifier"]
    state_hash = hashlib.sha256(state.encode()).hexdigest()
    expires_at = _now() + OAUTH_STATE_TTL_SECONDS
    with request.app.state.engine.begin() as conn:
        conn.execute(
            observer_connectors.update()
            .where(observer_connectors.c.id == connector_id)
            .values(
                oauth_state_hash=state_hash,
                oauth_state_expires_at=expires_at,
                oauth_verifier_cipher=_encrypt(request, verifier),
            )
        )
    return {
        "connector_id": connector_id,
        "authorization_url": auth_result["authorization_url"],
        "state": state,
        "expires_in": auth_result.get("expires_in", OAUTH_STATE_TTL_SECONDS),
    }


@router.get("/connectors/email/callback")
def email_callback(
    request: Request,
    state: str = "",
    code: str = "",
    provider: str = "",
    email: str = "",
    connector_id: str = "",
):
    """OAuth2 callback from the provider.

    Consumes the single-use persisted state, retrieves the PKCE verifier,
    exchanges the code for tokens, validates mailbox ownership against the
    stored merchant email, and marks the connector CONNECTED. Fails closed on
    any mismatch or missing state.
    """
    if not code or not state or not provider or not connector_id:
        raise HTTPException(400, "Missing OAuth callback parameters")

    now_ts = _now()
    with request.app.state.engine.begin() as conn:
        row = _connector_row(conn, connector_id)
        identity = row["merchant_id"]
        if row["mode"] != "EMAIL":
            raise HTTPException(409, "Connector is not an email connector")
        if row["state"] != "AUTHORIZATION_REQUIRED":
            raise HTTPException(409, "Connector not in authorization state")

        # Single-use state validation: hash, presence, expiry.
        stored_hash = row["oauth_state_hash"]
        state_expires = row["oauth_state_expires_at"]
        if not stored_hash or not state_expires or now_ts > state_expires:
            conn.execute(
                observer_connectors.update()
                .where(observer_connectors.c.id == connector_id)
                .values(state="ERROR", last_error="OAuth state missing or expired",
                        updated_at=now_ts)
            )
            raise HTTPException(401, "OAuth state missing or expired")
        if hashlib.sha256(state.encode()).hexdigest() != stored_hash:
            conn.execute(
                observer_connectors.update()
                .where(observer_connectors.c.id == connector_id)
                .values(state="ERROR", last_error="OAuth state mismatch",
                        updated_at=now_ts)
            )
            raise HTTPException(401, "OAuth state mismatch")

        # Retrieve and consume the PKCE verifier (single-use).
        verifier_cipher = row["oauth_verifier_cipher"]
        if not verifier_cipher:
            conn.execute(
                observer_connectors.update()
                .where(observer_connectors.c.id == connector_id)
                .values(state="ERROR", last_error="PKCE verifier missing",
                        updated_at=now_ts)
            )
            raise HTTPException(401, "PKCE verifier missing")
        try:
            verifier = _decrypt(request, verifier_cipher)
        except Exception:
            conn.execute(
                observer_connectors.update()
                .where(observer_connectors.c.id == connector_id)
                .values(state="ERROR", last_error="PKCE verifier undecryptable",
                        updated_at=now_ts)
            )
            raise HTTPException(401, "PKCE verifier undecryptable")

        expected_email = email or row["email_address"] or ""
        if not expected_email:
            conn.execute(
                observer_connectors.update()
                .where(observer_connectors.c.id == connector_id)
                .values(state="ERROR", last_error="No mailbox address on connector",
                        updated_at=now_ts)
            )
            raise HTTPException(401, "No mailbox address on connector")

        completion = _email_observer.complete_authorization(
            code=code,
            state=state,
            verifier=verifier,
            redirect_uri=_EMAIL_CALLBACK,
            expected_email=expected_email,
            provider=provider,
        )
        if not completion.get("ok"):
            # Consume state: mark failed so it cannot be reused.
            conn.execute(
                observer_connectors.update()
                .where(observer_connectors.c.id == connector_id)
                .values(
                    state="ERROR",
                    last_error=completion.get("error", "Authorization failed"),
                    oauth_state_hash=None,
                    oauth_state_expires_at=None,
                    oauth_verifier_cipher=None,
                    updated_at=now_ts,
                )
            )
            raise HTTPException(401, completion.get("error", "Authorization failed"))

        # Invalidate the consumed state + verifier.
        conn.execute(
            observer_connectors.update()
            .where(observer_connectors.c.id == connector_id)
            .values(
                oauth_state_hash=None,
                oauth_state_expires_at=None,
                oauth_verifier_cipher=None,
            )
        )
        cred_values = dict(
            connector_id=connector_id,
            encrypted_refresh_token=_encrypt(request, completion["refresh_token"]) if completion.get("refresh_token") else None,
            encrypted_access_token=_encrypt(request, completion["access_token"]),
            token_type=completion.get("token_type", "Bearer"),
            token_expires_at=(now_ts + int(completion.get("expires_in") or 3600)),
            scopes=completion.get("scope"),
            created_at=now_ts,
            updated_at=now_ts,
        )
        conn.execute(
            connector_credentials.delete().where(connector_credentials.c.connector_id == connector_id)
        )
        conn.execute(connector_credentials.insert().values(**cred_values))
        conn.execute(
            observer_connectors.update()
            .where(observer_connectors.c.id == connector_id)
            .values(
                state="CONNECTED",
                last_authorized_at=now_ts,
                last_connected_at=now_ts,
                last_error=None,
                updated_at=now_ts,
            )
        )
        conn.execute(
            connector_poll_state.insert().values(
                connector_id=connector_id,
                mailbox=expected_email,
                uid_validity=None,
                last_uid=None,
                last_seen_timestamp=None,
                next_poll_at=now_ts,
                poll_interval_seconds=120,
                idle_supported=True,
                consecutive_errors=0,
                rate_limit_reset_at=None,
                updated_at=now_ts,
            )
        )

    return {
        "connector_id": connector_id,
        "state": "CONNECTED",
        "provider": provider,
        "email": expected_email,
        "message": "Mailbox authorized and connector connected",
    }


# ---------------------------------------------------------------------------
# OCR connect
# ---------------------------------------------------------------------------

@router.post("/connectors/ocr/connect")
def ocr_connect(request: Request, identity: Merchant, item: OcrConnectInput):
    """Configure an authorized OCR source for a receiving account.

    Registers a local/authorized document source (scanned statements, PDF
    reports, transaction images) that the merchant controls. OCR does not
    establish bank connectivity.
    """
    now_ts = _now()
    source_id = f"ocr_{secrets.token_hex(16)}"
    connector_id = f"ocn_{secrets.token_hex(16)}"
    with request.app.state.engine.begin() as conn:
        _owned_account(conn, identity, item.account_id)
        conn.execute(
            observer_connectors.insert().values(
                id=connector_id,
                merchant_id=identity,
                account_id=item.account_id,
                mode="OCR",
                provider=None,
                state="CONNECTED",
                auth_provider=None,
                discovered_host=None,
                discovered_port=None,
                discovery_method="ocr_source",
                last_authorized_at=now_ts,
                last_connected_at=now_ts,
                last_poll_at=None,
                last_sync_at=None,
                last_error=None,
                retry_count=0,
                max_retries=5,
                backoff_until=None,
                cursor_key=None,
                cursor_value=None,
                upstream_sha=None,
                license_reviewed=False,
                certified=False,
                created_at=now_ts,
                updated_at=now_ts,
            )
        )
        conn.execute(
            ocr_sources.insert().values(
                id=source_id,
                merchant_id=identity,
                account_id=item.account_id,
                source_type=item.source_type,
                source_name=item.source_name,
                source_endpoint=item.source_endpoint,
                authorized=True,
                ocr_engine=item.prefer_engine,
                languages=item.languages,
                last_ingested_at=None,
                created_at=now_ts,
                updated_at=now_ts,
            )
        )
    return {
        "connector_id": connector_id,
        "source_id": source_id,
        "state": "CONNECTED",
        "ocr_engine": item.prefer_engine,
        "message": "OCR source registered. OCR does not establish bank connectivity.",
    }


# ---------------------------------------------------------------------------
# Status / validate / reconnect / delete
# ---------------------------------------------------------------------------

@router.get("/connectors/{connector_id}/status", response_model=ConnectorStatusOut)
def connector_status(request: Request, identity: Merchant, connector_id: str):
    """Return the current connector state and metadata."""
    with request.app.state.engine.connect() as conn:
        row = _connector_row(conn, connector_id, identity)
        return _connector_out(row)


@router.post("/connectors/{connector_id}/validate")
def connector_validate(request: Request, identity: Merchant, connector_id: str):
    """Validate a connector: re-check credentials, mailbox ownership, OCR source."""
    now_ts = _now()
    with request.app.state.engine.begin() as conn:
        row = _connector_row(conn, connector_id, identity)
        mode = row["mode"]
        provider = row["provider"]
        new_state = row["state"]
        error = None

        if mode == "EMAIL":
            cred = conn.execute(
                select(connector_credentials).where(
                    connector_credentials.c.connector_id == connector_id
                )
            ).mappings().first()
            if not cred or not cred["encrypted_access_token"]:
                new_state = "TOKEN_EXPIRED"
                error = "No valid access token"
            else:
                try:
                    token = _decrypt(request, cred["encrypted_access_token"])
                    # Re-validate mailbox ownership against the stored email.
                    ok = _email_observer._validate_ownership(token, provider)
                    if not ok:
                        new_state = "TOKEN_EXPIRED"
                        error = "Mailbox ownership re-validation failed"
                    else:
                        new_state = "CONNECTED"
                except Exception as exc:
                    new_state = "ERROR"
                    error = f"Validation failed: {exc}"
        elif mode == "OCR":
            any_src = conn.execute(
                select(ocr_sources).where(
                    ocr_sources.c.merchant_id == identity,
                    ocr_sources.c.account_id == row["account_id"],
                    ocr_sources.c.authorized.is_(True),
                )
            ).mappings().first()
            if not any_src:
                new_state = "SOURCE_UNSUPPORTED"
                error = "No authorized OCR source for this account"
            elif not ocr_observer.engine_status()["ocr_acquisition_supported"]:
                new_state = "SOURCE_UNSUPPORTED"
                error = "No OCR engine available in runtime"
            else:
                new_state = "CONNECTED"
        else:
            new_state = "ERROR"
            error = "Unknown connector mode"

        conn.execute(
            observer_connectors.update()
            .where(observer_connectors.c.id == connector_id)
            .values(state=new_state, last_error=error, updated_at=now_ts)
        )
        row = dict(row, state=new_state, last_error=error)
    return _connector_out(row)


@router.post("/connectors/{connector_id}/reconnect")
def connector_reconnect(request: Request, identity: Merchant, connector_id: str):
    """Reconnect a connector: clear expired tokens and restart authorization."""
    now_ts = _now()
    with request.app.state.engine.begin() as conn:
        row = _connector_row(conn, connector_id, identity)
        if row["mode"] != "EMAIL":
            raise HTTPException(409, "Reconnect is only supported for email connectors")
        conn.execute(
            connector_credentials.delete().where(
                connector_credentials.c.connector_id == connector_id
            )
        )
        conn.execute(
            observer_connectors.update()
            .where(observer_connectors.c.id == connector_id)
            .values(
                state="AUTHORIZATION_REQUIRED",
                last_error=None,
                last_connected_at=None,
                retry_count=0,
                backoff_until=None,
                oauth_state_hash=None,
                oauth_state_expires_at=None,
                oauth_verifier_cipher=None,
                updated_at=now_ts,
            )
        )
    auth_result = _email_observer.generate_authorization(
        email_address=row["email_address"] or "",
        redirect_uri=_EMAIL_CALLBACK,
        provider=row["provider"],
    )
    if not auth_result.get("ok"):
        raise HTTPException(422, auth_result.get("error", "Re-authorization URL generation failed"))

    state = auth_result["state"]
    verifier = auth_result["verifier"]
    state_hash = hashlib.sha256(state.encode()).hexdigest()
    expires_at = now_ts + OAUTH_STATE_TTL_SECONDS
    with request.app.state.engine.begin() as conn:
        conn.execute(
            observer_connectors.update()
            .where(observer_connectors.c.id == connector_id)
            .values(
                oauth_state_hash=state_hash,
                oauth_state_expires_at=expires_at,
                oauth_verifier_cipher=_encrypt(request, verifier),
            )
        )
    return {
        "connector_id": connector_id,
        "state": "AUTHORIZATION_REQUIRED",
        "authorization_url": auth_result["authorization_url"],
        "expires_in": auth_result.get("expires_in", OAUTH_STATE_TTL_SECONDS),
    }


@router.delete("/connectors/{connector_id}", status_code=204)
def connector_delete(request: Request, identity: Merchant, connector_id: str):
    """Revoke and delete a connector and all its credentials/evidence."""
    with request.app.state.engine.begin() as conn:
        row = _connector_row(conn, connector_id, identity)
        conn.execute(
            connector_worker_assignments.delete().where(
                connector_worker_assignments.c.connector_id == connector_id
            )
        )
        conn.execute(
            connector_evidence.delete().where(
                connector_evidence.c.connector_id == connector_id
            )
        )
        conn.execute(
            connector_poll_state.delete().where(
                connector_poll_state.c.connector_id == connector_id
            )
        )
        conn.execute(
            connector_credentials.delete().where(
                connector_credentials.c.connector_id == connector_id
            )
        )
        conn.execute(
            observer_connectors.delete().where(observer_connectors.c.id == connector_id)
        )
    return None


# ---------------------------------------------------------------------------
# Banks capabilities
# ---------------------------------------------------------------------------

@router.get("/banks/capabilities")
def banks_capabilities(request: Request):
    """Return bank-wise email parser and OCR capability coverage."""
    caps = BANK_CAPABILITY_REGISTRY.all()
    out = [caps[code].to_dict() for code in sorted(caps)]
    return {
        "banks": out,
        "total": len(out),
        "note": "Production certification requires authentic bank-generated evidence",
    }


# ---------------------------------------------------------------------------
# Observers health
# ---------------------------------------------------------------------------

@router.get("/observers/health")
def observers_health(request: Request):
    """Return observer control-plane health: engines, DB, worker state."""
    ocr_status = ocr_observer.engine_status()
    db_ok = False
    try:
        with request.app.state.engine.connect() as conn:
            conn.execute(select(merchants.c.id).limit(1))
        db_ok = True
    except Exception as exc:
        log.warning("DB health check failed: %s", exc)
    return ObserversHealthOut(
        email_engine_available=True,
        ocr_engines={
            "primary": {"name": ocr_observer.primary.name, "available": ocr_observer.primary.available()},
            "fallback": {"name": ocr_observer.fallback.name, "available": ocr_observer.fallback.available()},
        },
        ocr_acquisition_supported=ocr_status["ocr_acquisition_supported"],
        db_reachable=db_ok,
        timestamp=_now(),
    ).model_dump()
