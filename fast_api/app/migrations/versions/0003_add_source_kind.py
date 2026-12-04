"""Store whether a scene uses video, photo, or generated text card media."""
from alembic import op
import sqlalchemy as sa


revision = "0003_add_source_kind"
down_revision = "0002_add_auth_tenancy"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("job_sources", sa.Column(
        "kind", sa.String(length=16), nullable=False, server_default="video"
    ))


def downgrade():
    op.drop_column("job_sources", "kind")
