"""Store only request timestamps for the assistant's per-user rate limit."""
from alembic import op
import sqlalchemy as sa

revision = "0007_assistant_requests"
down_revision = "0006_youtube_studio"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("assistant_requests", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("user_hash", sa.String(64), nullable=False),
                    sa.Column("requested_at", sa.Integer(), nullable=False))
    op.create_index("ix_assistant_requests_user_time", "assistant_requests", ["user_hash", "requested_at"])


def downgrade():
    op.drop_index("ix_assistant_requests_user_time", table_name="assistant_requests")
    op.drop_table("assistant_requests")
