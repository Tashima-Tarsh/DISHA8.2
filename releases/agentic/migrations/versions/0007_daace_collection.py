"""DAACE collection engine schema.

Revision ID: 0007_daace_collection
Revises: 0006_device_enrollment
branch_labels = None
depends_on = None

The DAACE (DISHA Adaptive Agent Collection Engine) tables and the daace_id
column on callback_outbox are created by checkout.agentic_storage.initialize()
-> metadata.create_all() under the PostgreSQL advisory lock on every application
startup, and ensure_schema() adds backward-compatible columns. This revision
records the schema version without duplicating object creation, consistent with
the existing Agentic Pay migration convention (see 0006_device_enrollment).

Tables:
  ap_daace_instances, ap_daace_resource_ownership, ap_daace_signals,
  ap_daace_reservations, ap_daace_bank_evidence, ap_daace_matches,
  ap_daace_certificates

Column additions:
  ap_callback_outbox.daace_id (nullable VARCHAR(48)) — enables DAACE
  certificates to enqueue authenticated merchant callbacks through the
  existing transactional outbox. ap_callback_outbox.order_id is made nullable
  so a callback row may reference either a P2P order or a DAACE instance.
"""

from alembic import op

revision = "0007_daace_collection"
down_revision = "0006_device_enrollment"
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
