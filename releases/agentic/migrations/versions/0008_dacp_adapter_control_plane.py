"""DACP Adapter Control Plane schema.

Revision ID: 0008_dacp_adapter_control_plane
Revises: 0007_daace_collection
branch_labels = None
depends_on = None

The DACP (DISHA Adapter Control Plane) tables are declared in
checkout.agentic_storage and created by checkout.agentic_storage.initialize()
-> metadata.create_all() under the PostgreSQL advisory lock on every application
startup. ensure_schema() adds backward-compatible columns (e.g. secret_arn on
ap_dacp_adapter_registry). This revision records the schema version without
duplicating object creation, consistent with the existing Agentic Pay migration
convention.

Tables:
  ap_dacp_adapter_registry — Adapter registry with state and configuration
  ap_dacp_adapter_health_history — Health check history with latency
  ap_dacp_agent_registry — Agent registry with tenant scoping
  ap_dacp_agent_capabilities — Agent capabilities with restriction flags
  ap_dacp_execution_jobs — Execution jobs with retry and dead-letter
  ap_dacp_execution_receipts — Execution receipts from adapters
  ap_dacp_observation_provenance — Observation provenance tracking
  ap_dacp_integration_audit_events — Integration audit trail

Column additions:
  ap_dacp_adapter_registry.secret_arn (nullable VARCHAR(512)) — AWS Secrets
  Manager ARN for encrypted adapter credentials
"""

from alembic import op

revision = "0008_dacp_adapter_control_plane"
down_revision = "0007_daace_collection"
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
