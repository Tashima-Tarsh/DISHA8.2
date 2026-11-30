"""DAACE collection engine schema.

Revision ID: 0007_daace_collection
Revises: 0006_device_enrollment
branch_labels = None
depends_on = None

The DAACE (DISHA Adaptive Agent Collection Engine) tables are created and kept
current by checkout.agentic_storage.initialize() -> metadata.create_all() under
the PostgreSQL advisory lock on every application startup. This revision records
the schema version without duplicating object creation, consistent with the
existing Agentic Pay migration convention (see 0006_device_enrollment).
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
