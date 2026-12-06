"""Agentic Pay storage is independent of the checkout service."""
import os

from sqlalchemy import (
    BigInteger, Boolean, Float, Column, ForeignKey, ForeignKeyConstraint, Integer, MetaData,
    String, Table, Text, UniqueConstraint, create_engine, inspect, text,
)
from sqlalchemy.engine import make_url

metadata = MetaData()
merchants = Table(
    "ap_merchants", metadata,
    Column("id", String(32), primary_key=True),
    Column("name", String(150), nullable=False),
    Column("token_hash", String(64), unique=True, nullable=False),
    Column("email", String(254), nullable=True),
    Column("callback_url", String(1024), nullable=True),
)
merchant_clerk_bindings = Table(
    "ap_merchant_clerk_bindings", metadata,
    Column("subject_hash", String(64), primary_key=True),
    Column("merchant_id", ForeignKey("ap_merchants.id"), nullable=False, unique=True),
)
subscriptions = Table(
    "ap_subscriptions", metadata,
    Column("merchant_id", ForeignKey("ap_merchants.id"), primary_key=True),
    Column("subject", String(64), unique=True, nullable=False),
    Column("slug", String(30), unique=True, nullable=False),
    Column("gst", String(15), nullable=False),
    Column("bank_cipher", Text, nullable=False),
    Column("monthly_volume", BigInteger, nullable=False),
    Column("period", String(8), nullable=False),
    Column("trial_until", BigInteger, nullable=False),
    Column("paid_until", BigInteger),
)
daily_issuance = Table(
    "ap_daily_issuance", metadata,
    Column("mobile_key", String(64), primary_key=True),
    Column("day", String(10), primary_key=True),
    Column("reserved_paise", BigInteger, nullable=False),
)
accounts = Table(
    "ap_accounts", metadata,
    Column("id", String(32), primary_key=True),
    Column("merchant_id", ForeignKey("ap_merchants.id"), nullable=False, index=True),
    Column("vpa", String(321), unique=True, nullable=False),
    Column("bank", String(100), nullable=False),
    Column("holder", String(100), nullable=False),
    Column("account_cipher", Text, nullable=False),
    Column("mobile_cipher", Text, nullable=False),
    Column("last4", String(4), nullable=False),
    Column("account_type", String(8), nullable=False),
    Column("mcc", String(4)),
    UniqueConstraint("merchant_id", "id"),
)
merchant_mailboxes = Table(
    "ap_merchant_mailboxes", metadata,
    Column("account_id", String(32), primary_key=True),
    Column("merchant_id", String(32), nullable=False),
    Column("email", String(254), nullable=False),
    Column("refresh_cipher", Text),
    Column("connected_at", BigInteger),
    Column("last_checked_at", BigInteger),
    Column("next_poll_at", BigInteger, nullable=False, server_default="0"),
    Column("last_poll_status", String(48)),
    Column("state_digest", String(64), unique=True),
    Column("state_expires", BigInteger),
    Column("verifier_cipher", Text),
    ForeignKeyConstraint(
        ["merchant_id", "account_id"], ["ap_accounts.merchant_id", "ap_accounts.id"],
        ondelete="CASCADE",
    ),
    UniqueConstraint("merchant_id", "email"),
)
agent_sessions = Table(
    "ap_agent_sessions", metadata,
    Column("account_id", ForeignKey("ap_accounts.id"), primary_key=True),
    Column("agent_id", String(32), unique=True, nullable=False),
    Column("state", String(32), nullable=False),
    Column("expires", BigInteger, nullable=False),
)
orders = Table(
    "ap_orders", metadata,
    Column("id", String(48), primary_key=True),
    Column("merchant_id", ForeignKey("ap_merchants.id"), nullable=False, index=True),
    Column("account_id", String(32), nullable=False),
    Column("amount_minor", Integer, nullable=False),
    Column("created", BigInteger, nullable=False),
    Column("expires", BigInteger, nullable=False),
    Column("status", String(16), nullable=False),
    Column("mode", String(4), nullable=False, default="P2P"),
    Column("upi_id", String(321)),
    ForeignKeyConstraint(["merchant_id", "account_id"], ["ap_accounts.merchant_id", "ap_accounts.id"]),
)
jobs = Table(
    "ap_verification_jobs", metadata,
    Column("order_id", ForeignKey("ap_orders.id"), primary_key=True),
    Column("created", BigInteger, nullable=False),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("dispatched", Integer, nullable=False, server_default="0"),
    Column("retry_at", BigInteger, nullable=False, server_default="0"),
)
# Pilot: never recycle an allocated amount automatically, including expired orders.
amount_reservations = Table(
    "ap_amount_reservations", metadata,
    Column("order_id", ForeignKey("ap_orders.id"), primary_key=True),
    Column("account_id", ForeignKey("ap_accounts.id"), nullable=False),
    Column("payable_minor", Integer, nullable=False),
    UniqueConstraint("account_id", "payable_minor"),
)
# Reference-only checkouts can share an amount without sharing payment identity.
reference_checkout_orders = Table(
    "ap_reference_checkout_orders", metadata,
    Column("order_id", ForeignKey("ap_orders.id"), primary_key=True),
    Column("payment_reference", String(35), nullable=False, unique=True),
    Column("bank_rrn", String(12)),
)
# Explicitly marked repeat-amount UAT orders are observational only.
shared_test_orders = Table(
    "ap_shared_test_orders", metadata,
    Column("order_id", ForeignKey("ap_orders.id"), primary_key=True),
)
# Email-only pilot: separate from financial evidence consumption.
email_test_config = Table(
    "ap_email_test_config", metadata,
    Column("id", Integer, primary_key=True),
    Column("account_id", ForeignKey("ap_accounts.id"), nullable=False),
    Column("mailbox", String(254), nullable=False),
    Column("sender", String(254), nullable=False),
    Column("credential_cipher", Text, nullable=False),
    Column("version", String(64), nullable=False),
    Column("last_poll", BigInteger),
    Column("status", String(32), nullable=False),
)
email_test_orders = Table(
    "ap_email_test_orders", metadata,
    Column("order_id", ForeignKey("ap_orders.id"), primary_key=True),
    Column("account_id", ForeignKey("ap_accounts.id"), nullable=False),
    Column("config_version", String(64), nullable=False),
)
email_test_observations = Table(
    "ap_email_test_observations", metadata,
    Column("order_id", ForeignKey("ap_orders.id"), primary_key=True),
    Column("account_id", ForeignKey("ap_accounts.id"), nullable=False),
    Column("reference", String(12), nullable=False, unique=True),
    Column("amount_minor", Integer, nullable=False),
    Column("message_digest", String(64), nullable=False, unique=True),
    # NULL on historical observations: never infer an exact reference retroactively.
    Column("order_reference", String(35), nullable=True),
    Column("sent_at", BigInteger, nullable=False),
    Column("observed_at", BigInteger, nullable=False),
)
# Bank-authenticated credits without a checkout reference are never order evidence.
email_unassigned_credits = Table(
    "ap_email_unassigned_credits", metadata,
    Column("reference", String(12), primary_key=True),
    Column("account_id", ForeignKey("ap_accounts.id"), nullable=False, index=True),
    Column("config_version", String(64), nullable=False),
    Column("amount_minor", Integer, nullable=False),
    Column("message_digest", String(64), nullable=False, unique=True),
    Column("sent_at", BigInteger, nullable=False),
    Column("observed_at", BigInteger, nullable=False),
)
# Display-only metadata from authenticated bank messages. Never settlement evidence.
email_credit_details = Table(
    "ap_email_credit_details", metadata,
    Column("message_digest", String(64), primary_key=True),
    Column("account_id", ForeignKey("ap_accounts.id"), nullable=False, index=True),
    Column("reference", String(12), nullable=False),
    Column("payer_name", String(150), nullable=False),
)
# First-party bank-credit test callbacks are separate from order callbacks.
email_credit_callbacks = Table(
    "ap_email_credit_callbacks", metadata,
    Column("reference", ForeignKey("ap_email_unassigned_credits.reference"), primary_key=True),
    Column("id", String(48), nullable=False, unique=True),
    Column("created_at", BigInteger, nullable=False),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("next_retry_at", BigInteger, nullable=False),
    Column("delivered_at", BigInteger),
    Column("dead_lettered_at", BigInteger),
)
# Only an independently authenticated source may eventually consume this ledger.
# No public or worker ingestion endpoint is enabled by this schema.
evidence_consumption = Table(
    "ap_evidence_consumption", metadata,
    Column("reference_namespace", String(64), primary_key=True),
    Column("reference_digest", String(64), primary_key=True),
    Column("order_id", ForeignKey("ap_orders.id"), unique=True, nullable=False),
    Column("created", BigInteger, nullable=False),
)
# Latest live-evidence verdict used by both checkout and the merchant ledger.
# No image, audio, raw reference, payee text, balance, or account data is stored.
settlement_states = Table(
    "ap_settlement_states", metadata,
    Column("order_id", ForeignKey("ap_orders.id"), primary_key=True),
    Column("state", String(32), nullable=False),
    Column("observed_minor", Integer),
    Column("updated", BigInteger, nullable=False),
)
# Short-lived, single-use capabilities bind each live frame to one checkout.
# Only the challenge digest is stored; the browser holds the raw challenge.
live_verification_challenges = Table(
    "ap_live_verification_challenges", metadata,
    Column("challenge_digest", String(64), primary_key=True),
    Column("order_id", ForeignKey("ap_orders.id"), nullable=False, index=True),
    Column("created", BigInteger, nullable=False),
    Column("expires", BigInteger, nullable=False),
)
# Visual deduplication only; never consumes the financial evidence ledger.
receipt_observations = Table(
    "ap_receipt_observations", metadata,
    Column("order_id", ForeignKey("ap_orders.id"), primary_key=True),
    Column("frame_digest", String(64), unique=True, nullable=False),
    Column("reference_digest", String(64), unique=True, nullable=False),
    Column("decision", String(32), nullable=False),
    Column("created", BigInteger, nullable=False),
    Column("expires", BigInteger, nullable=False),
)
audit = Table(
    "ap_audit", metadata,
    Column("id", BigInteger().with_variant(Integer, "sqlite"), primary_key=True),
    Column("merchant_id", ForeignKey("ap_merchants.id"), index=True),
    Column("order_id", String(48), index=True),
    Column("event", String(48), nullable=False),
    Column("detail", Text, nullable=True),
    Column("created", BigInteger, nullable=False),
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

# Short-lived, single-use pairing codes generated by the owner workspace.
pairing_codes = Table(
    "ap_pairing_codes", metadata,
    Column("code_hash", String(64), primary_key=True),
    Column("merchant_id", ForeignKey("ap_merchants.id"), nullable=False, index=True),
    Column("agent_id", String(32), nullable=False, index=True),
    Column("device_id", String(64), nullable=True),
    Column("expires", BigInteger, nullable=False),
    Column("used", BigInteger, nullable=True),
    Column("created", BigInteger, nullable=False),
)

# Device authentication credentials (hashed) issued after successful pairing.
device_credentials = Table(
    "ap_device_credentials", metadata,
    Column("device_id", String(64), ForeignKey("ap_devices.device_id", use_alter=True, name="fk_device_credentials_device"), primary_key=True),
    Column("credential_hash", String(64), nullable=False),
    Column("created", BigInteger, nullable=False),
    Column("expires", BigInteger, nullable=True),
    Column("revoked", BigInteger, nullable=True),
)

# Transaction-specific evidence submitted by an enrolled receiver device.
device_observations = Table(
    "ap_device_observations", metadata,
    Column("observation_id", String(64), primary_key=True),
    Column("device_id", String(64), ForeignKey("ap_devices.device_id", use_alter=True, name="fk_device_observations_device"), nullable=False, index=True),
    Column("order_id", String(48), ForeignKey("ap_orders.id"), nullable=False, index=True),
    Column("merchant_id", ForeignKey("ap_merchants.id"), nullable=False, index=True),
    Column("account_id", String(32), ForeignKey("ap_accounts.id"), nullable=False, index=True),
    Column("amount_paise", Integer, nullable=False),
    Column("currency", String(8), nullable=False),
    Column("transaction_reference", String(128), nullable=True),
    Column("observation_direction", String(16), nullable=False),
    Column("evidence_provenance", String(32), nullable=False),
    Column("observation_timestamp", BigInteger, nullable=False),
    Column("checkout_created", BigInteger, nullable=False),
    Column("checkout_expires", BigInteger, nullable=False),
    Column("state", String(32), nullable=False, server_default="OBSERVATION_RECEIVED"),
    Column("created", BigInteger, nullable=False),
    Column("matched_at", BigInteger, nullable=True),
    Column("decision", String(32), nullable=True),
    Column("rejection_reason", String(64), nullable=True),
)

# Device heartbeat records for online/offline state tracking.
device_heartbeats = Table(
    "ap_device_heartbeats", metadata,
    Column("id", BigInteger().with_variant(Integer, "sqlite"), primary_key=True),
    Column("device_id", String(64), ForeignKey("ap_devices.device_id", use_alter=True, name="fk_device_heartbeats_device"), nullable=False, index=True),
    Column("received_at", BigInteger, nullable=False),
    Column("created", BigInteger, nullable=False),
)

# Incoming merchant credit events observed on the device.
# One row per unique event_id; idempotent redelivery preserves prior state.
credit_events = Table(
    "ap_credit_events", metadata,
    Column("event_id", String(64), primary_key=True),
    Column("device_id", String(64), ForeignKey("ap_devices.device_id", use_alter=True, name="fk_credit_events_device"), nullable=False, index=True),
    Column("merchant_id", String(32), ForeignKey("ap_merchants.id"), nullable=False, index=True),
    Column("amount_paise", Integer, nullable=False),
    Column("currency", String(8), nullable=False),
    Column("observation_direction", String(16), nullable=False),
    Column("receiving_account_id", String(32), ForeignKey("ap_accounts.id"), nullable=False, index=True),
    Column("transaction_reference", String(128), nullable=True, index=True),
    Column("observation_timestamp", BigInteger, nullable=False),
    Column("source_app_id", String(256), nullable=True),
    Column("state", String(32), nullable=False, server_default="OBSERVATION_RECEIVED"),
    Column("matched_order_id", String(48), nullable=True, index=True),
    Column("created", BigInteger, nullable=False),
    Column("updated", BigInteger, nullable=False),
)


merchant_profiles = Table(
    "ap_merchant_profiles", metadata,
    Column("id", String(32), primary_key=True),
    Column("clerk_user_id", String(255), nullable=False, unique=True),
    Column("email", String(254), nullable=False),
    Column("business_name", String(150), nullable=False),
    Column("gst_number", String(15)),
    Column("tier", String(20), server_default=text("'starter'")),
    Column("monthly_volume_estimate", BigInteger),
    Column("api_key_hash", String(64)),
    Column("api_key_prefix", String(20)),
    Column("subscription_status", String(20), server_default=text("'trial'")),
    Column("trial_ends_at", BigInteger),
    Column("created_at", BigInteger, nullable=False),
    Column("updated_at", BigInteger),
)

upi_ledger = Table(
    "ap_upi_ledger", metadata,
    Column("id", String(48), primary_key=True),
    Column("upi_id", String(321), nullable=False),
    Column("merchant_id", String(32), ForeignKey("ap_merchants.id"), nullable=False),
    Column("order_id", String(48)),
    Column("amount_minor", BigInteger, nullable=False),
    Column("currency", String(8), server_default=text("'INR'")),
    Column("direction", String(16), server_default=text("'outgoing'")),
    Column("created", BigInteger, nullable=False),
    Column("status", String(16), server_default=text("'pending'")),
    Column("cooldown_until", BigInteger),
    Column("daily_count", Integer, server_default=text("0")),
    Column("daily_volume", BigInteger, server_default=text("0")),
    Column("penalty_until", BigInteger),
    Column("blacklisted", Boolean, server_default=text("FALSE")),
    Column("success_rate", Float, server_default=text("1.0")),
    Column("last_transaction", BigInteger),
)

upi_health = Table(
    "ap_upi_health", metadata,
    Column("upi_id", String(321), primary_key=True),
    Column("merchant_id", String(32), ForeignKey("ap_merchants.id"), nullable=False),
    Column("cooldown_until", BigInteger, server_default=text("0")),
    Column("daily_count", Integer, server_default=text("0")),
    Column("daily_volume", BigInteger, server_default=text("0")),
    Column("last_daily_reset", BigInteger, server_default=text("0")),
    Column("rapid_fire_count", Integer, server_default=text("0")),
    Column("rapid_fire_window_start", BigInteger, server_default=text("0")),
    Column("penalty_until", BigInteger, server_default=text("0")),
    Column("blacklisted", Boolean, server_default=text("FALSE")),
    Column("blacklist_reason", String(200)),
    Column("success_count", Integer, server_default=text("0")),
    Column("failure_count", Integer, server_default=text("0")),
    Column("success_rate", Float, server_default=text("1.0")),
    Column("last_transaction", BigInteger, server_default=text("0")),
    Column("warmup_required", Boolean, server_default=text("FALSE")),
)

upi_rotation_log = Table(
    "ap_upi_rotation_log", metadata,
    Column("id", String(48), primary_key=True),
    Column("merchant_id", String(32), ForeignKey("ap_merchants.id"), nullable=False),
    Column("upi_id", String(321), nullable=False),
    Column("order_id", String(48)),
    Column("amount_minor", BigInteger),
    Column("decision", String(32), nullable=False),
    Column("reason", String(200)),
    Column("correlation_id", String(64)),
    Column("created", BigInteger, nullable=False),
)

workers = Table(
    "ap_workers", metadata,
    Column("id", String(48), primary_key=True),
    Column("merchant_id", String(32), ForeignKey("ap_merchants.id"), nullable=False),
    Column("device_id", String(48), nullable=False),
    Column("worker_index", Integer, nullable=False),
    Column("upi_id", String(321)),
    Column("upi_app", Text, nullable=False),
    Column("status", Text, nullable=False, server_default=text("'IDLE'")),
    Column("current_order_id", String(48)),
    Column("last_heartbeat", BigInteger, server_default=text("0")),
    Column("auto_mode", Boolean, server_default=text("FALSE")),
    Column("daily_txns", Integer, server_default=text("0")),
    Column("daily_volume", BigInteger, server_default=text("0")),
    Column("created_at", BigInteger, nullable=False),
    Column("updated_at", BigInteger, nullable=False),
)

device_upi_apps = Table(
    "ap_device_upi_apps", metadata,
    Column("id", String(48), primary_key=True),
    Column("device_id", String(48), ForeignKey("ap_devices.device_id"), nullable=False),
    Column("app_name", Text, nullable=False),
    Column("app_package", Text, nullable=False),
    Column("is_installed", Boolean, server_default=text("FALSE")),
    Column("is_enabled", Boolean, server_default=text("FALSE")),
    Column("last_checked", BigInteger, server_default=text("0")),
    Column("created_at", BigInteger, nullable=False),
)

automation_config = Table(
    "ap_automation_config", metadata,
    Column("id", String(48), primary_key=True),
    Column("merchant_id", String(32), ForeignKey("ap_merchants.id"), nullable=False),
    Column("device_id", String(48), nullable=False),
    Column("auto_checkout", Boolean, server_default=text("FALSE")),
    Column("auto_verify", Boolean, server_default=text("FALSE")),
    Column("auto_refund", Boolean, server_default=text("FALSE")),
    Column("auto_rotate_upi", Boolean, server_default=text("FALSE")),
    Column("daily_txn_target", Integer, server_default=text("100")),
    Column("min_amount_paise", Integer, server_default=text("100")),
    Column("max_amount_paise", Integer, server_default=text("100000000")),
    Column("p2p_daily_cap_paise", Integer, server_default=text("7000000")),
    Column("created_at", BigInteger, nullable=False),
    Column("updated_at", BigInteger, nullable=False),
)

auto_checkout = Table(
    "ap_auto_checkout", metadata,
    Column("id", String(48), primary_key=True),
    Column("merchant_id", String(32), ForeignKey("ap_merchants.id"), nullable=False),
    Column("device_id", String(48), nullable=False),
    Column("worker_id", String(48)),
    Column("upi_id", String(321)),
    Column("amount_minor", BigInteger, nullable=False),
    Column("mode", Text, nullable=False, server_default=text("'P2P'")),
    Column("status", Text, nullable=False, server_default=text("'PENDING'")),
    Column("order_id", String(48)),
    Column("checkout_path", String(255)),
    Column("expires_at", BigInteger, nullable=False),
    Column("created_at", BigInteger, nullable=False),
    Column("processed_at", BigInteger),
    Column("error", Text),
)

# Durable merchant callback outbox — transactional callback delivery with
# bounded retries and dead-letter handling. Every settlement/terminal state
# change enqueues exactly one callback; dispatch is idempotent.
callback_outbox = Table(
    "ap_callback_outbox", metadata,
    Column("id", String(48), primary_key=True),
    Column("order_id", String(48), ForeignKey("ap_orders.id"), nullable=True, index=True),
    Column("daace_id", String(48), nullable=True),
    Column("merchant_id", String(32), ForeignKey("ap_merchants.id"), nullable=False, index=True),
    Column("callback_url", String(1024), nullable=False),
    Column("event_type", String(32), nullable=False),
    Column("payload_hash", String(64), nullable=False),
    Column("payload_json", Text),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("max_attempts", Integer, nullable=False, server_default="10"),
    Column("next_retry_at", BigInteger, nullable=False),
    Column("delivered_at", BigInteger, nullable=True),
    Column("last_error", Text, nullable=True),
    Column("created_at", BigInteger, nullable=False),
    Column("dead_lettered_at", BigInteger, nullable=True),
)

# Refund/reversal state machine — preserves historical verification of the
# original incoming credit. A refund is never "completed" without authenticated
# reversal evidence. States: refund_requested, refund_pending, refund_confirmed,
# bank_reversal, refund_rejected.
refund_requests = Table(
    "ap_refund_requests", metadata,
    Column("id", String(48), primary_key=True),
    Column("order_id", String(48), ForeignKey("ap_orders.id"), nullable=False, index=True),
    Column("daace_id", String(48), ForeignKey("ap_daace_instances.id"), nullable=True, index=True),
    Column("merchant_id", String(32), ForeignKey("ap_merchants.id"), nullable=False, index=True),
    Column("device_id", String(48), nullable=False),
    Column("reason", String(200), nullable=False),
    Column("refund_state", String(32), nullable=False, server_default=text("'refund_requested'")),
    Column("original_amount_paise", Integer, nullable=False),
    Column("original_rrn", String(128), nullable=True),
    Column("original_financially_verified", Boolean, nullable=False, server_default=text("FALSE")),
    Column("reversal_evidence_digest", String(64), nullable=True),
    Column("reversal_confirmed_at", BigInteger, nullable=True),
    Column("created_at", BigInteger, nullable=False),
    Column("updated_at", BigInteger, nullable=False),
    Column("resolved_at", BigInteger, nullable=True),
)

# ============================================================================
# OBSERVER CONTROL PLANE — Universal Email & OCR Merchant Connector
# Centralized, multi-tenant connector state for email and OCR observation.
# One connector row per (merchant_id, account_id, mode). Tenant isolation is
# enforced by the composite (merchant_id, account_id) foreign key.
# Connector states: NOT_CONFIGURED, AUTHORIZATION_REQUIRED, CONNECTING,
# CONNECTED, MONITORING, DEGRADED, TOKEN_EXPIRED, REAUTHORIZATION_REQUIRED,
# SOURCE_UNSUPPORTED, ERROR, REVOKED.
# Observation modes: EMAIL, OCR, HYBRID.
# ============================================================================

OBSERVER_CONNECTOR_STATES = (
    "NOT_CONFIGURED", "AUTHORIZATION_REQUIRED", "CONNECTING", "CONNECTED",
    "MONITORING", "DEGRADED", "TOKEN_EXPIRED", "REAUTHORIZATION_REQUIRED",
    "SOURCE_UNSUPPORTED", "ERROR", "REVOKED",
)
OBSERVER_MODES = ("EMAIL", "OCR", "HYBRID")
EMAIL_PROVIDERS = (
    "gmail", "google_workspace", "outlook", "microsoft_365", "yahoo",
    "zoho", "fastmail", "icloud", "custom_imap",
)

observer_connectors = Table(
    "ap_observer_connectors", metadata,
    Column("id", String(48), primary_key=True),
    Column("merchant_id", String(32), nullable=False, index=True),
    Column("account_id", String(32), nullable=False, index=True),
    Column("mode", String(16), nullable=False, server_default=text("'EMAIL'")),
    Column("provider", String(32), nullable=True),
    Column("state", String(32), nullable=False, server_default=text("'NOT_CONFIGURED'")),
    Column("auth_provider", String(32), nullable=True),
    Column("discovered_host", String(255), nullable=True),
    Column("discovered_port", Integer, nullable=True),
    Column("discovery_method", String(32), nullable=True),
    Column("email_address", String(254), nullable=True),
    Column("oauth_state_hash", String(64), nullable=True),
    Column("oauth_state_expires_at", BigInteger, nullable=True),
    Column("oauth_verifier_cipher", Text, nullable=True),
    Column("last_authorized_at", BigInteger, nullable=True),
    Column("last_connected_at", BigInteger, nullable=True),
    Column("last_poll_at", BigInteger, nullable=True),
    Column("last_sync_at", BigInteger, nullable=True),
    Column("last_error", Text, nullable=True),
    Column("retry_count", Integer, nullable=False, server_default=text("0")),
    Column("max_retries", Integer, nullable=False, server_default=text("5")),
    Column("backoff_until", BigInteger, nullable=True),
    Column("cursor_key", String(128), nullable=True),
    Column("cursor_value", String(255), nullable=True),
    Column("upstream_sha", String(64), nullable=True),
    Column("license_reviewed", Boolean, nullable=False, server_default=text("FALSE")),
    Column("certified", Boolean, nullable=False, server_default=text("FALSE")),
    Column("created_at", BigInteger, nullable=False),
    Column("updated_at", BigInteger, nullable=False),
    ForeignKeyConstraint(
        ["merchant_id", "account_id"], ["ap_accounts.merchant_id", "ap_accounts.id"],
        ondelete="CASCADE",
    ),
    UniqueConstraint("merchant_id", "account_id", "mode", name="uq_observer_connector_mode"),
)

connector_credentials = Table(
    "ap_connector_credentials", metadata,
    Column("connector_id", String(48), ForeignKey("ap_observer_connectors.id", ondelete="CASCADE"), primary_key=True),
    Column("encrypted_refresh_token", Text, nullable=True),
    Column("encrypted_access_token", Text, nullable=True),
    Column("encrypted_app_password", Text, nullable=True),
    Column("token_type", String(32), nullable=True),
    Column("token_expires_at", BigInteger, nullable=True),
    Column("scopes", Text, nullable=True),
    Column("created_at", BigInteger, nullable=False),
    Column("updated_at", BigInteger, nullable=False),
)

connector_poll_state = Table(
    "ap_connector_poll_state", metadata,
    Column("connector_id", String(48), ForeignKey("ap_observer_connectors.id", ondelete="CASCADE"), primary_key=True),
    Column("mailbox", String(254), nullable=True),
    Column("uid_validity", String(64), nullable=True),
    Column("last_uid", String(64), nullable=True),
    Column("last_seen_timestamp", BigInteger, nullable=True),
    Column("next_poll_at", BigInteger, nullable=False, server_default="0"),
    Column("poll_interval_seconds", Integer, nullable=False, server_default=text("120")),
    Column("idle_supported", Boolean, nullable=False, server_default=text("FALSE")),
    Column("consecutive_errors", Integer, nullable=False, server_default=text("0")),
    Column("rate_limit_reset_at", BigInteger, nullable=True),
    Column("updated_at", BigInteger, nullable=False),
)

bank_parser_registry = Table(
    "ap_bank_parser_registry", metadata,
    Column("bank_code", String(16), primary_key=True),
    Column("bank_name", String(120), nullable=False),
    Column("country", String(8), nullable=False, server_default=text("'IN'")),
    Column("documented_email_available", Boolean, nullable=False, server_default=text("FALSE")),
    Column("parser_available", Boolean, nullable=False, server_default=text("FALSE")),
    Column("authenticated_upi_credit_coverage", Boolean, nullable=False, server_default=text("FALSE")),
    Column("production_certified", Boolean, nullable=False, server_default=text("FALSE")),
    Column("parser_module", String(128), nullable=True),
    Column("parser_version", String(32), nullable=True),
    Column("source_repository", String(255), nullable=True),
    Column("source_commit", String(64), nullable=True),
    Column("license", String(64), nullable=True),
    Column("supported_languages", Text, nullable=True),
    Column("notes", Text, nullable=True),
    Column("updated_at", BigInteger, nullable=False),
)

bank_capability = Table(
    "ap_bank_capability", metadata,
    Column("bank_code", String(16), ForeignKey("ap_bank_parser_registry.bank_code", ondelete="CASCADE"), primary_key=True),
    Column("real_time_email_notification", Boolean, nullable=False, server_default=text("FALSE")),
    Column("statement_only_email", Boolean, nullable=False, server_default=text("FALSE")),
    Column("ocr_authorized_source", Boolean, nullable=False, server_default=text("FALSE")),
    Column("documented_notification_format", Text, nullable=True),
    Column("authentication_controls", Text, nullable=True),
    Column("blocker", Text, nullable=True),
    Column("certification_status", String(32), nullable=False, server_default=text("'NOT_CERTIFIED'")),
    Column("updated_at", BigInteger, nullable=False),
)

ocr_sources = Table(
    "ap_ocr_sources", metadata,
    Column("id", String(48), primary_key=True),
    Column("merchant_id", String(32), nullable=False, index=True),
    Column("account_id", String(32), nullable=False, index=True),
    Column("source_type", String(32), nullable=False),
    Column("source_name", String(150), nullable=False),
    Column("source_endpoint", String(512), nullable=True),
    Column("authorized", Boolean, nullable=False, server_default=text("FALSE")),
    Column("ocr_engine", String(32), nullable=False, server_default=text("'paddleocr'")),
    Column("languages", Text, nullable=True),
    Column("last_ingested_at", BigInteger, nullable=True),
    Column("created_at", BigInteger, nullable=False),
    Column("updated_at", BigInteger, nullable=False),
    ForeignKeyConstraint(
        ["merchant_id", "account_id"], ["ap_accounts.merchant_id", "ap_accounts.id"],
        ondelete="CASCADE",
    ),
)

ocr_extractions = Table(
    "ap_ocr_extractions", metadata,
    Column("id", String(48), primary_key=True),
    Column("source_id", String(48), ForeignKey("ap_ocr_sources.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("document_type", String(64), nullable=False),
    Column("bank_code", String(16), nullable=True),
    Column("engine_used", String(32), nullable=False),
    Column("amount_paise", Integer, nullable=True),
    Column("currency", String(8), nullable=True),
    Column("rrn", String(128), nullable=True),
    Column("upi_id", String(321), nullable=True),
    Column("account_identifier", String(128), nullable=True),
    Column("transaction_timestamp", BigInteger, nullable=True),
    Column("credit_debit", String(16), nullable=True),
    Column("remarks", Text, nullable=True),
    Column("evidence_digest", String(64), nullable=False),
    Column("authenticity_verified", Boolean, nullable=False, server_default=text("FALSE")),
    Column("receipt_image_hash", String(64), nullable=True),
    Column("created_at", BigInteger, nullable=False),
)

connector_evidence = Table(
    "ap_connector_evidence", metadata,
    Column("id", String(48), primary_key=True),
    Column("connector_id", String(48), ForeignKey("ap_observer_connectors.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("account_id", String(32), nullable=False, index=True),
    Column("merchant_id", String(32), nullable=False, index=True),
    Column("source_type", String(16), nullable=False),
    Column("amount_paise", Integer, nullable=False),
    Column("currency", String(8), nullable=False, server_default=text("'INR'")),
    Column("rrn", String(128), nullable=True, index=True),
    Column("upi_id", String(321), nullable=True),
    Column("receiving_account_identifier", String(128), nullable=True),
    Column("transaction_timestamp", BigInteger, nullable=False),
    Column("credit_debit", String(16), nullable=False),
    Column("checkout_reference", String(35), nullable=True),
    Column("sender_authentication", Text, nullable=True),
    Column("evidence_digest", String(64), nullable=False, unique=True, index=True),
    Column("raw_reference", String(128), nullable=True),
    Column("matched_daace_id", String(48), nullable=True, index=True),
    Column("consumed", Boolean, nullable=False, server_default=text("FALSE")),
    Column("observer_ingestion_timestamp", BigInteger, nullable=False),
    Column("created_at", BigInteger, nullable=False),
)

connector_worker_assignments = Table(
    "ap_connector_worker_assignments", metadata,
    Column("id", String(48), primary_key=True),
    Column("connector_id", String(48), ForeignKey("ap_observer_connectors.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("worker_id", String(48), nullable=False, index=True),
    Column("worker_type", String(32), nullable=False),
    Column("assigned_at", BigInteger, nullable=False),
    Column("last_heartbeat", BigInteger, nullable=True),
    Column("active", Boolean, nullable=False, server_default=text("TRUE")),
)

# ============================================================================
# DAACE — DISHA Adaptive Agent Collection Engine
# Durable collection state. One DAACE identity per accepted payment request.
# Receiving-resource ownership is PostgreSQL-enforced via row locking and the
# daace_resource_ownership table (maximum one active owner per account).
# ============================================================================

DAACE_STATES = (
    "CREATED", "RESERVED", "DISPATCHED", "COPIED", "OBSERVING",
    "CREDIT_MATCHED", "CERTIFIED", "CLOSED", "TIMEOUT",
    "RECONCILIATION_REQUIRED",
)
DAACE_TERMINAL_STATES = ("CLOSED", "TIMEOUT", "RECONCILIATION_REQUIRED")
DAACE_OBSERVATION_WINDOW_SECONDS = 60
DAACE_ROLLING_WINDOW_SECONDS = 86400
DAACE_MAX_COLLECTION_PAISE = 7000000          # ₹70,000 per account per rolling 24h
DAACE_MAX_SUCCESSFUL_PAYMENTS = 1000          # per account per rolling 24h

daace_instances = Table(
    "ap_daace_instances", metadata,
    Column("id", String(48), primary_key=True),
    Column("public_identity", String(64), unique=True, nullable=False, index=True),
    Column("merchant_id", String(32), index=True, nullable=False),
    Column("account_id", String(32), index=True, nullable=False),
    Column("amount_paise", Integer, nullable=False),
    Column("currency", String(8), nullable=False, server_default=text("'INR'")),
    Column("state", String(32), nullable=False, server_default=text("'CREATED'")),
    Column("receiving_vpa", String(321), nullable=False),
    Column("test_session_digest", String(48), nullable=True),
    Column("fencing_token", BigInteger, nullable=False, server_default=text("0")),
    Column("created_at", BigInteger, nullable=False),
    Column("updated_at", BigInteger, nullable=False),
    Column("closed_at", BigInteger, nullable=True),
    Column("first_copy_at", BigInteger, nullable=True),
    Column("observation_window_ends_at", BigInteger, nullable=True),
    Column("bank_credit_timestamp", BigInteger, nullable=True),
    Column("bank_rrn", String(128), nullable=True),
    Column("amount_matched", Boolean, nullable=False, server_default=text("FALSE")),
    Column("rrn_consumed", Boolean, nullable=False, server_default=text("FALSE")),
    Column("financially_verified", Boolean, nullable=False, server_default=text("FALSE")),
    Column("payment_status", String(32), nullable=False, server_default=text("'PENDING'")),
    Column("credit_confirmed", Boolean, nullable=False, server_default=text("FALSE")),
    Column("certificate_id", String(48), nullable=True),
    Column("terminal", Boolean, nullable=False, server_default=text("FALSE")),
    ForeignKeyConstraint(["merchant_id", "account_id"], ["ap_accounts.merchant_id", "ap_accounts.id"]),
)

daace_resource_ownership = Table(
    "ap_daace_resource_ownership", metadata,
    Column("account_id", String(32), primary_key=True),
    Column("current_daace_id", String(48), nullable=True, unique=True, index=True),
    Column("fencing_token", BigInteger, nullable=False, server_default=text("0")),
    Column("owned_at", BigInteger, nullable=True),
    Column("released_at", BigInteger, nullable=True),
    Column("account_id_fk", String(32), ForeignKey("ap_accounts.id"), nullable=False),
)

daace_signals = Table(
    "ap_daace_signals", metadata,
    Column("id", String(48), primary_key=True),
    Column("daace_id", String(48), ForeignKey("ap_daace_instances.id"), nullable=False, index=True),
    Column("event", String(32), nullable=False),
    Column("client_ts", BigInteger, nullable=True),
    Column("server_ts", BigInteger, nullable=False),
    Column("created_at", BigInteger, nullable=False),
)

daace_reservations = Table(
    "ap_daace_reservations", metadata,
    Column("id", String(48), primary_key=True),
    Column("daace_id", String(48), ForeignKey("ap_daace_instances.id"), nullable=False, unique=True, index=True),
    Column("account_id", String(32), ForeignKey("ap_accounts.id"), nullable=False, index=True),
    Column("amount_paise", Integer, nullable=False),
    Column("state", String(32), nullable=False, server_default=text("'outstanding'")),
    Column("created_at", BigInteger, nullable=False),
    Column("released_at", BigInteger, nullable=True),
)

daace_bank_evidence = Table(
    "ap_daace_bank_evidence", metadata,
    Column("id", String(48), primary_key=True),
    Column("event_id", String(64), unique=True, nullable=False, index=True),
    Column("account_id", String(32), ForeignKey("ap_accounts.id"), nullable=False, index=True),
    Column("amount_paise", Integer, nullable=False),
    Column("currency", String(8), nullable=False, server_default=text("'INR'")),
    Column("rrn", String(128), unique=True, nullable=True, index=True),
    Column("bank_credit_timestamp", BigInteger, nullable=False),
    Column("observer_ingestion_timestamp", BigInteger, nullable=False),
    Column("evidence_digest", String(64), nullable=False),
    Column("matched_daace_id", String(48), nullable=True, index=True),
    Column("consumed", Boolean, nullable=False, server_default=text("FALSE")),
    Column("created_at", BigInteger, nullable=False),
)

daace_matches = Table(
    "ap_daace_matches", metadata,
    Column("id", String(48), primary_key=True),
    Column("daace_id", String(48), ForeignKey("ap_daace_instances.id"), nullable=False, index=True),
    Column("bank_evidence_id", String(48), ForeignKey("ap_daace_bank_evidence.id"), nullable=False, unique=True, index=True),
    Column("match_type", String(16), nullable=False),
    Column("score", Float, nullable=True),
    Column("amount_match", Boolean, nullable=False, server_default=text("FALSE")),
    Column("account_match", Boolean, nullable=False, server_default=text("FALSE")),
    Column("time_eligible", Boolean, nullable=False, server_default=text("FALSE")),
    Column("rrn_unused", Boolean, nullable=False, server_default=text("FALSE")),
    Column("ownership_valid", Boolean, nullable=False, server_default=text("FALSE")),
    Column("evidence_authentic", Boolean, nullable=False, server_default=text("FALSE")),
    Column("created_at", BigInteger, nullable=False),
)

daace_certificates = Table(
    "ap_daace_certificates", metadata,
    Column("id", String(48), primary_key=True),
    Column("daace_id", String(48), ForeignKey("ap_daace_instances.id"), nullable=False, unique=True, index=True),
    Column("certificate_id", String(64), unique=True, nullable=False, index=True),
    Column("schema_version", String(16), nullable=False),
    Column("amount_paise", Integer, nullable=False),
    Column("currency", String(8), nullable=False, server_default=text("'INR'")),
    Column("rrn", String(128), nullable=False),
    Column("bank_credit_timestamp", BigInteger, nullable=False),
    Column("collection_duration_seconds", Integer, nullable=True),
    Column("evidence_digest", String(64), nullable=False),
    Column("signature", Text, nullable=False),
    Column("key_id", String(256), nullable=True),
    Column("certified_at", BigInteger, nullable=False),
    Column("canonical_payload", Text, nullable=False),
)

# ============================================================================
# DACP — DISHA Adapter Control Plane
# Centralized integration layer for all adapters (Paperclip, OpenClaw,
# Mobilerun, Agency-Agents, Hermes, Open-AutoGLM).
# Persisted adapter state: registry, configuration, health history, agent
# registry, capabilities, heartbeats, assignments, execution jobs, receipts,
# observation provenance, integration audit events.
# ============================================================================

DACP_STATES = (
    "NOT_CONFIGURED", "DISABLED", "CONNECTING", "CONNECTED", "DEGRADED",
    "UNREACHABLE", "AUTH_FAILED", "RATE_LIMITED", "ERROR",
)

DACP_ADAPTERS = (
    "paperclip", "openclaw", "mobilerun", "agency_agents",
    "hermes_agent", "open_autoglm",
)

dacp_adapter_registry = Table(
    "ap_dacp_adapter_registry", metadata,
    Column("adapter_name", String(64), primary_key=True),
    Column("display_name", String(150), nullable=False),
    Column("framework", String(64), nullable=False),
    Column("purpose", Text, nullable=False),
    Column("upstream_url", String(512), nullable=True),
    Column("pinned_sha", String(64), nullable=True),
    Column("boundary_mode", String(128), nullable=False),
    Column("license_reviewed", Boolean, nullable=False, server_default=text("FALSE")),
    Column("state", String(32), nullable=False, server_default=text("'NOT_CONFIGURED'")),
    Column("configured", Boolean, nullable=False, server_default=text("FALSE")),
    Column("upstream_cloned", Boolean, nullable=False, server_default=text("FALSE")),
    Column("auth_mode", String(64), nullable=True),
    Column("api_base_url", String(512), nullable=True),
    Column("secret_arn", String(512), nullable=True),
    Column("last_checked", BigInteger, nullable=True),
    Column("created_at", BigInteger, nullable=False),
    Column("updated_at", BigInteger, nullable=False),
    Column("disabled_reason", Text, nullable=True),
)

dacp_adapter_health_history = Table(
    "ap_dacp_adapter_health_history", metadata,
    Column("id", String(48), primary_key=True),
    Column("adapter_name", String(64), ForeignKey("ap_dacp_adapter_registry.adapter_name"), nullable=False, index=True),
    Column("state", String(32), nullable=False),
    Column("health_check_ok", Boolean, nullable=False, server_default=text("FALSE")),
    Column("latency_ms", Integer, nullable=True),
    Column("error_message", Text, nullable=True),
    Column("checked_at", BigInteger, nullable=False),
)

dacp_agent_registry = Table(
    "ap_dacp_agent_registry", metadata,
    Column("agent_id", String(48), primary_key=True),
    Column("adapter_name", String(64), ForeignKey("ap_dacp_adapter_registry.adapter_name"), nullable=False, index=True),
    Column("upstream_agent_id", String(128), nullable=True),
    Column("display_name", String(150), nullable=True),
    Column("tenant_id", String(32), ForeignKey("ap_merchants.id"), nullable=True, index=True),
    Column("capabilities", Text, nullable=True),
    Column("state", String(32), nullable=False, server_default=text("'CONNECTED'")),
    Column("last_heartbeat", BigInteger, nullable=True),
    Column("created_at", BigInteger, nullable=False),
    Column("updated_at", BigInteger, nullable=False),
)

dacp_agent_capabilities = Table(
    "ap_dacp_agent_capabilities", metadata,
    Column("id", String(48), primary_key=True),
    Column("agent_id", String(48), ForeignKey("ap_dacp_agent_registry.agent_id"), nullable=False, index=True),
    Column("skill_id", String(128), nullable=False),
    Column("skill_name", String(150), nullable=False),
    Column("version", String(32), nullable=True),
    Column("description", Text, nullable=True),
    Column("restricted", Boolean, nullable=False, server_default=text("FALSE")),
    Column("created_at", BigInteger, nullable=False),
)

dacp_execution_jobs = Table(
    "ap_dacp_execution_jobs", metadata,
    Column("job_id", String(48), primary_key=True),
    Column("adapter_name", String(64), ForeignKey("ap_dacp_adapter_registry.adapter_name"), nullable=False, index=True),
    Column("agent_id", String(48), ForeignKey("ap_dacp_agent_registry.agent_id"), nullable=True, index=True),
    Column("merchant_id", String(32), ForeignKey("ap_merchants.id"), nullable=True, index=True),
    Column("task_type", String(64), nullable=False),
    Column("task_payload", Text, nullable=True),
    Column("status", String(32), nullable=False, server_default=text("'PENDING'")),
    Column("result", Text, nullable=True),
    Column("error_message", Text, nullable=True),
    Column("attempts", Integer, nullable=False, server_default=text("0")),
    Column("max_attempts", Integer, nullable=False, server_default=text("5")),
    Column("next_retry_at", BigInteger, nullable=True),
    Column("created_at", BigInteger, nullable=False),
    Column("updated_at", BigInteger, nullable=False),
    Column("completed_at", BigInteger, nullable=True),
)

dacp_execution_receipts = Table(
    "ap_dacp_execution_receipts", metadata,
    Column("receipt_id", String(48), primary_key=True),
    Column("job_id", String(48), ForeignKey("ap_dacp_execution_jobs.job_id"), nullable=False, index=True),
    Column("adapter_name", String(64), nullable=False),
    Column("task_type", String(64), nullable=False),
    Column("receipt_payload", Text, nullable=False),
    Column("idempotency_key", String(128), nullable=False, unique=True),
    Column("received_at", BigInteger, nullable=False),
    Column("verified", Boolean, nullable=False, server_default=text("FALSE")),
)

dacp_observation_provenance = Table(
    "ap_dacp_observation_provenance", metadata,
    Column("provenance_id", String(48), primary_key=True),
    Column("adapter_name", String(64), nullable=False),
    Column("source_type", String(64), nullable=False),
    Column("source_id", String(128), nullable=False),
    Column("order_id", String(48), ForeignKey("ap_orders.id"), nullable=True, index=True),
    Column("merchant_id", String(32), ForeignKey("ap_merchants.id"), nullable=True, index=True),
    Column("amount_paise", Integer, nullable=True),
    Column("transaction_reference", String(128), nullable=True),
    Column("evidence_digest", String(64), nullable=False),
    Column("received_at", BigInteger, nullable=False),
    Column("consumed", Boolean, nullable=False, server_default=text("FALSE")),
    Column("consumed_at", BigInteger, nullable=True),
)

dacp_integration_audit_events = Table(
    "ap_dacp_integration_audit_events", metadata,
    Column("id", String(48), primary_key=True),
    Column("adapter_name", String(64), nullable=False, index=True),
    Column("event_type", String(64), nullable=False),
    Column("event_detail", Text, nullable=True),
    Column("actor", String(128), nullable=True),
    Column("created_at", BigInteger, nullable=False),
)

def isolated_database_url():
    configured = os.environ.get("AGENTIC_DATABASE_URL")
    if not configured:
        raise RuntimeError("AGENTIC_DATABASE_URL is required")
    url = make_url(configured)
    if (
        url.drivername not in {"postgres", "postgresql", "postgresql+psycopg"}
        or url.database != "agenticpay"
        or url.username != "agenticpay"
        or not url.password
    ):
        raise RuntimeError("Use a dedicated PostgreSQL database and role named agenticpay")
    return url.set(drivername="postgresql+psycopg")


def make_engine():
    return create_engine(isolated_database_url(), pool_pre_ping=True, hide_parameters=True)


def initialize(engine):
    with engine.begin() as connection:
        database, role = connection.execute(text("SELECT current_database(), current_user")).one()
        if (database, role) != ("agenticpay", "agenticpay"):
            raise RuntimeError("Agentic Pay database identity check failed")
        connection.execute(text("SELECT pg_advisory_xact_lock(69151541)"))
        if any(
            name.startswith("checkout_") or name == "alembic_version"
            for name in inspect(connection).get_table_names(schema="public")
        ):
            raise RuntimeError("Legacy checkout objects found in Agentic Pay database")
        metadata.create_all(connection)


def expire_previous_uat_links(engine, *, merchant_id, cutoff, timestamp):
    """Expire open links from a fixed historical window, preserving every record."""
    if not isinstance(cutoff, int) or not 0 < cutoff <= timestamp:
        raise ValueError("Invalid checkout expiry cutoff")
    with engine.begin() as conn:
        result = conn.execute(orders.update().where(
            orders.c.merchant_id == merchant_id,
            orders.c.created <= cutoff,
            orders.c.expires > timestamp,
            orders.c.status.in_(("AWAITING_PAYMENT", "PENDING")),
        ).values(expires=cutoff))
        return result.rowcount


def ensure_schema(engine):
    """Create missing tables and add backward-compatible columns."""
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(69151541)"))
        metadata.create_all(connection)
        inspector = inspect(connection)
        for table, additions in {
            "ap_audit": {"order_id": "VARCHAR(48)", "detail": "TEXT"},
            "ap_merchants": {"email": "VARCHAR(254)", "callback_url": "VARCHAR(1024)"},
            "ap_orders": {"mode": "VARCHAR(4) DEFAULT 'P2P'", "upi_id": "VARCHAR(321)"},
            "ap_callback_outbox": {"payload_json": "TEXT", "daace_id": "VARCHAR(48)"},
            "ap_email_test_observations": {"order_reference": "VARCHAR(35)"},
            "ap_daace_instances": {"test_session_digest": "VARCHAR(48)", "financially_verified": "BOOLEAN DEFAULT FALSE", "payment_status": "VARCHAR(32) DEFAULT 'PENDING'", "credit_confirmed": "BOOLEAN DEFAULT FALSE"},
            "ap_merchant_mailboxes": {"next_poll_at": "BIGINT NOT NULL DEFAULT 0", "last_poll_status": "VARCHAR(48)"},
            "ap_observer_connectors": {"email_address": "VARCHAR(254)", "next_poll_at": "BIGINT NOT NULL DEFAULT 0", "oauth_state_hash": "VARCHAR(64)", "oauth_state_expires_at": "BIGINT", "oauth_verifier_cipher": "TEXT"},
            "ap_dacp_adapter_registry": {"secret_arn": "VARCHAR(512)"},
        }.items():
            columns = {c["name"] for c in inspector.get_columns(table)}
            for name, definition in additions.items():
                if name not in columns:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
        # Allow callback_outbox rows to reference either a P2P order or a DAACE instance.
        if connection.dialect.name == "postgresql":
            connection.execute(
                text("ALTER TABLE ap_callback_outbox ALTER COLUMN order_id DROP NOT NULL")
            )
            connection.execute(text("ALTER TABLE ap_daace_certificates ALTER COLUMN key_id TYPE VARCHAR(256)"))
