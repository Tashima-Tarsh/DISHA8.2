"""Database setup shared by the application and migrations."""
import os

from sqlalchemy import (
    BigInteger, Boolean, Column, ForeignKey, Index, Integer, MetaData, String, Table,
    Text, create_engine,
)
from sqlalchemy.engine import URL


def database_url():
    url = os.getenv("DATABASE_URL")
    if url:
        if url.startswith(("postgres://", "postgresql://")):
            url = "postgresql+psycopg://" + url.split("://", 1)[1]
        if not url.startswith("postgresql+psycopg://"):
            raise RuntimeError("DATABASE_URL must point to PostgreSQL")
        return url
    if os.getenv("RAILWAY_ENVIRONMENT") or (os.getenv("PDEP_REQUIRE_POSTGRES") == "1" and os.getenv("DATABASE_URL")):
        raise RuntimeError("DATABASE_URL is required for deployment")
    db_path = os.getenv("PDEP_DB") or ("/tmp/checkout-v2.sqlite3" if os.name != "nt" else "checkout-v2.sqlite3")
    return URL.create("sqlite", database=db_path)


def make_engine():
    return create_engine(database_url(), pool_pre_ping=True, hide_parameters=True)


metadata = MetaData()
sessions = Table(
    "checkout_sessions", metadata,
    Column("id", String(64), primary_key=True),
    Column("token_hash", String(64), nullable=False),
    Column("nonce", String(64), nullable=False),
    Column("mode", String(3), nullable=False),
    Column("vpa", String(321), nullable=False),
    Column("name", String(80), nullable=False),
    Column("amount", Integer, nullable=False),
    Column("mcc", String(4)),
    Column("expires", Integer, nullable=False, index=True),
    Column("state", String(40), nullable=False),
    Column("financially_verified", Boolean, nullable=False, default=False),
    Column("tr", String(35)),
    Column("t_depart", Integer),
    Column("callback", String(512)),
)
events = Table(
    "checkout_events", metadata,
    Column("sid", String(64), primary_key=True),
    Column("kind", String(40), primary_key=True),
    Column("created", Integer, nullable=False),
)
receipts = Table(
    "checkout_receipts", metadata,
    Column("issuer", String(32), primary_key=True),
    Column("reference", String(128), primary_key=True),
)

# Real UPI debit evidence captured per session. Recorded when the payer
# returns from their UPI app and reports what they observed (UTR, amount
# from SMS/success screen). server_confirmed=True only when the server's
# own evidence source (bank webhook / PSP confirmation) independently
# matches — never from client-submitted UTR alone.
debit_evidence = Table(
    "checkout_debit_evidence", metadata,
    Column("sid", String(64), primary_key=True),
    Column("utr", String(128)),
    Column("payer_transaction_id", String(128)),
    Column("amount_minor", Integer),
    Column("payee_vpa", String(321)),
    Column("claimed_paid_at", Integer),
    Column("source", String(40), nullable=False),
    Column("server_confirmed", Boolean, nullable=False, default=False),
    Column("created", Integer, nullable=False),
)

creation_limits = Table(
    "checkout_creation_limits", metadata,
    Column("bucket", Integer, primary_key=True),
    Column("count", Integer, nullable=False),
)

# A single operator-owned tenant's persistent UI appearance.
checkout_settings = Table(
    "checkout_settings", metadata,
    Column("id", Integer, primary_key=True),
    Column("brand_name", String(40), nullable=False),
    Column("headline", String(70), nullable=False),
    Column("accent", String(7), nullable=False),
    Column("theme", String(20), nullable=False),
    Column("logo_letter", String(1), nullable=False),
)

# Operator-managed routing inventory; never used as debit evidence.
vpa_routes = Table(
    "checkout_vpa_routes", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("route_key", String(64), nullable=False),
    Column("mode", String(3), nullable=False),
    Column("vpa", String(321), nullable=False),
    Column("mcc", String(4)),
    Column("priority", Integer, nullable=False),
    Column("enabled", Boolean, nullable=False),
    Index("ix_checkout_vpa_routes_match", "route_key", "mode", "enabled", "priority"),
)

# Registered receiver devices bound to one merchant and one agent.
devices = Table(
    "ap_devices", metadata,
    Column("device_id", String(64), primary_key=True),
    Column("merchant_id", ForeignKey("ap_merchants.id"), nullable=False, index=True),
    Column("agent_id", String(32), nullable=False, index=True),
    Column("public_key_pem", Text, nullable=False),
    Column("state", String(32), nullable=False, server_default="ENROLLMENT_PENDING"),
    Column("created", BigInteger, nullable=False),
    Column("last_heartbeat", BigInteger, nullable=True),
    Column("app_version", String(32), nullable=True),
    Column("revoked_at", BigInteger, nullable=True),
    Column("revoked_reason", String(64), nullable=True),
)
