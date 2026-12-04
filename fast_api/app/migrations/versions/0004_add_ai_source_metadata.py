"""Persist the model and generation mode for generated scene sources."""
from alembic import op
import sqlalchemy as sa


revision = "0004_add_ai_source_metadata"
down_revision = "0003_add_source_kind"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("job_sources", sa.Column("model", sa.String(length=255), nullable=True))
    op.add_column("job_sources", sa.Column("generation_mode", sa.String(length=16), nullable=True))


def downgrade():
    op.drop_column("job_sources", "generation_mode")
    op.drop_column("job_sources", "model")
