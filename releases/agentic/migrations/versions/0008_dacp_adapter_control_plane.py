"""DACP Adapter Control Plane schema.

Revision ID: 0008_dacp_adapter_control_plane
Revises: 0007_daace_collection
branch_labels = None
depends_on = None

The DACP (DISHA Adapter Control Plane) tables are declared in
checkout.agentic_storage and created by checkout.agentic_storage.initialize()
-> metadata.create_all() under the PostgreSQL advisory lock on every application
startup. ensure_schema() adds backward-compatible columns (e.g. secret_arn,
merchant_id, last_checked on ap_dacp_adapter_registry). This migration records
the schema version and provides explicit DDL + rollback for the DACP tables.

Tables:
  ap_dacp_adapter_registry — Adapter registry with state and configuration
  ap_dacp_adapter_health_history — Health check history with latency
  ap_dacp_agent_registry — Agent registry with tenant scoping
  ap_dacp_agent_capabilities — Agent capabilities with restriction flags
  ap_dacp_execution_jobs — Execution jobs with retry and dead-letter
  ap_dacp_execution_receipts — Execution receipts from adapters
  ap_dacp_observation_provenance — Observation provenance tracking
  ap_dacp_integration_audit_events — Integration audit trail

Column additions in this revision:
  ap_dacp_adapter_registry.secret_arn (nullable VARCHAR(512)) — AWS Secrets
  Manager ARN for encrypted adapter credentials
  ap_dacp_adapter_registry.last_checked (nullable BIGINT) — Last health check
  timestamp for stale-health detection
  ap_dacp_execution_jobs.merchant_id (nullable VARCHAR(32), FK ap_merchants.id) —
  Tenant-scoped merchant ownership
  ap_dacp_execution_receipts.idempotency_key (nullable VARCHAR(128)) — Idempotency
  key for deduplicated execution receipts
  ap_dacp_observation_provenance.merchant_id (nullable VARCHAR(32), FK ap_merchants.id) —
  Tenant-scoped merchant ownership
"""

from alembic import op
import sqlalchemy as sa

revision = "0008_dacp_adapter_control_plane"
down_revision = "0007_daace_collection"
branch_labels = None
depends_on = None


def upgrade():
    # ap_dacp_adapter_registry: add secret_arn and last_checked
    op.add_column(
        "ap_dacp_adapter_registry",
        sa.Column("secret_arn", sa.String(512), nullable=True),
    )
    op.add_column(
        "ap_dacp_adapter_registry",
        sa.Column("last_checked", sa.BigInteger(), nullable=True),
    )
    # ap_dacp_execution_jobs: add merchant_id FK
    op.add_column(
        "ap_dacp_execution_jobs",
        sa.Column(
            "merchant_id",
            sa.String(32),
            sa.ForeignKey("ap_merchants.id"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_ap_dacp_execution_jobs_merchant_id",
        "ap_dacp_execution_jobs",
        ["merchant_id"],
    )
    # ap_dacp_observation_provenance: add merchant_id FK
    op.add_column(
        "ap_dacp_observation_provenance",
        sa.Column(
            "merchant_id",
            sa.String(32),
            sa.ForeignKey("ap_merchants.id"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_ap_dacp_observation_provenance_merchant_id",
        "ap_dacp_observation_provenance",
        ["merchant_id"],
    )
    # ap_dacp_execution_receipts: add idempotency_key for deduplication
    op.add_column(
        "ap_dacp_execution_receipts",
        sa.Column(
            "idempotency_key",
            sa.String(128),
            nullable=False,
            unique=True,
        ),
    )


def downgrade():
    # Drop indexes and columns in reverse order
    op.drop_index(
        "ix_ap_dacp_observation_provenance_merchant_id",
        table_name="ap_dacp_observation_provenance",
    )
    op.drop_column("ap_dacp_observation_provenance", "merchant_id")

    op.drop_index(
        "ix_ap_dacp_execution_jobs_merchant_id",
        table_name="ap_dacp_execution_jobs",
    )
    op.drop_column("ap_dacp_execution_jobs", "merchant_id")

    op.drop_column("ap_dacp_adapter_registry", "last_checked")
    op.drop_column("ap_dacp_adapter_registry", "secret_arn")
    op.drop_column("ap_dacp_execution_receipts", "idempotency_key")
