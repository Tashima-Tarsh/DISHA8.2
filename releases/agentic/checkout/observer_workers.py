"""Background observer workers for continuous polling of email and OCR sources.

Runs inside the Agentic Pay FastAPI lifespan. Polls all CONNECTED/MONITORING
connectors, parses authenticated evidence, and ingests into DAACE.
"""
from __future__ import annotations

import asyncio
import logging
import time

from sqlalchemy import select

from checkout.agentic_storage import (
    observer_connectors,
    connector_poll_state,
    connector_credentials,
    ocr_sources,
)
from checkout.universal_email_observer import email_observer_engine
from checkout.bank_email_parsers import AuthResult
from checkout.daace_observer_integration import (
    ingest_email_observation,
    ingest_ocr_extraction,
)
from checkout import agentic_daace
from checkout.ocr_observer import ocr_observer

log = logging.getLogger("observer_workers")

EMAIL_POLL_INTERVAL = 120
OCR_POLL_INTERVAL = 300


def poll_email_connectors(app) -> int:
    """Poll all due email connectors. Returns number of new observations ingested."""
    engine = app.state.engine
    total = 0
    observer: UniversalEmailObserver = email_observer_engine

    with engine.begin() as conn:
        rows = conn.execute(
            select(observer_connectors, connector_poll_state, connector_credentials)
            .join(
                connector_poll_state,
                connector_poll_state.c.connector_id == observer_connectors.c.id,
            )
            .join(
                connector_credentials,
                connector_credentials.c.connector_id == observer_connectors.c.id,
            )
            .where(
                observer_connectors.c.mode == "EMAIL",
                observer_connectors.c.state.in_(("CONNECTED", "MONITORING")),
                connector_poll_state.c.next_poll_at <= int(time.time()),
                connector_credentials.c.encrypted_access_token.is_not(None),
            )
            .order_by(connector_poll_state.c.next_poll_at)
        ).mappings().all()

    now_ts = int(time.time())
    for row in rows:
        connector_id = row["id"]
        identity = row["merchant_id"]
        account_id = row["account_id"]
        provider = row["provider"]
        host = row["discovered_host"]
        port = row["discovered_port"] or 993
        email_address = row["email_address"]
        encrypted_token = row["encrypted_access_token"]

        try:
            access_token = app.state.account_cipher.decrypt(
                encrypted_token.encode()
            ).decode()
        except Exception:
            log.warning("Cannot decrypt access token for connector %s", connector_id)
            continue

        # Build a connector-like dict for the observer poll (OAuth bearer token).
        connector = {
            "id": connector_id,
            "provider": provider,
            "email_address": email_address,
            "auth_type": row["auth_provider"],
            "imap_host": host,
            "imap_port": port,
            "idle_supported": bool(row["idle_supported"]),
        }

        result = observer.poll_oauth(connector, access_token, max_messages=50)
        new_obs = result.get("observations", []) or []
        interval = EMAIL_POLL_INTERVAL
        if result.get("error"):
            interval = min(EMAIL_POLL_INTERVAL * 2, 600)
            new_obs = []

        with engine.begin() as conn2:
            agentic_daace._lock_account(conn2, account_id)
            for obs in new_obs:
                auth = AuthResult(
                    dkim=False, spf=False, dmarc=False,
                    trusted_receiver=False, passed=False,
                    reason="imap_oauth_without_dkim_dmarc",
                )
                try:
                    ingest_email_observation(
                        engine,
                        connector_id=connector_id,
                        merchant_id=identity,
                        account_id=account_id,
                        parsed=obs,
                        auth=auth.to_dict(),
                        received_at=int(time.time()),
                    )
                    total += 1
                except Exception as exc:
                    log.warning(
                        "Email evidence ingestion failed for connector %s: %s",
                        connector_id, exc,
                    )
            conn2.execute(
                connector_poll_state.update()
                .where(connector_poll_state.c.connector_id == connector_id)
                .values(
                    next_poll_at=int(time.time()) + interval,
                    updated_at=int(time.time()),
                )
            )
    return total


def poll_ocr_sources(app) -> int:
    """Poll authorized OCR sources that have a configured endpoint."""
    engine = app.state.engine
    total = 0
    now_ts = int(time.time())

    with engine.begin() as conn:
        rows = conn.execute(
            select(ocr_sources, observer_connectors.c.id.label("connector_id"))
            .join(
                observer_connectors,
                (observer_connectors.c.account_id == ocr_sources.c.account_id) &
                (observer_connectors.c.merchant_id == ocr_sources.c.merchant_id) &
                (observer_connectors.c.mode == "OCR"),
            )
            .where(ocr_sources.c.authorized.is_(True),
                   ocr_sources.c.source_endpoint.is_not(None))
        ).mappings().all()

    for row in rows:
        source_id = row["id"]
        connector_id = row["connector_id"]
        source_endpoint = row["source_endpoint"]
        try:
            from urllib.request import Request as UrlRequest, urlopen
            req = UrlRequest(source_endpoint, headers={"Accept": "*/*"})
            with urlopen(req, timeout=15) as resp:
                data = resp.read(8 * 1024 * 1024)
            extraction = ocr_observer.run(
                data, source_id=source_id,
                document_type=row["source_type"],
                prefer_engine=row["ocr_engine"] or "paddleocr",
                languages=(
                    row["languages"].split(",") if row["languages"] else None
                ),
                auth={"passed": True, "reason": "authorized_ocr_source"},
            )
            if extraction.rejection_reason:
                log.warning(
                    "OCR extraction rejected for source %s: %s",
                    source_id, extraction.rejection_reason,
                )
                continue
            ingest_ocr_extraction(
                engine,
                connector_id=connector_id,
                merchant_id=row["merchant_id"],
                account_id=row["account_id"],
                extraction=extraction.to_dict(),
                auth={"passed": True, "reason": "authorized_ocr_source"},
            )
            total += 1
            with engine.begin() as conn2:
                conn2.execute(
                    ocr_sources.update()
                    .where(ocr_sources.c.id == source_id)
                    .values(
                        last_ingested_at=int(time.time()),
                        updated_at=int(time.time()),
                    )
                )
        except Exception as exc:
            log.warning("OCR poll failed for source %s: %s", source_id, exc)
    return total


async def observer_email_worker(app, stopped):
    while not stopped.is_set():
        try:
            await asyncio.to_thread(poll_email_connectors, app)
        except Exception:
            log.warning("Email observer worker failed")
        try:
            await asyncio.wait_for(stopped.wait(), timeout=EMAIL_POLL_INTERVAL)
        except TimeoutError:
            pass


async def observer_ocr_worker(app, stopped):
    while not stopped.is_set():
        try:
            await asyncio.to_thread(poll_ocr_sources, app)
        except Exception:
            log.warning("OCR observer worker failed")
        try:
            await asyncio.wait_for(stopped.wait(), timeout=OCR_POLL_INTERVAL)
        except TimeoutError:
            pass
