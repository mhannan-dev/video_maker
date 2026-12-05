"""Store media use history and the licence version used by each source."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0005_media_usage_and_licences"
down_revision = "0004_add_ai_source_metadata"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "media_usage",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("job_id", sa.String(length=255), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("video_id", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("signature", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_media_usage_workspace_used_at", "media_usage", ["workspace_id", "used_at"]
    )
    op.create_index(
        "ix_media_usage_workspace_provider_video", "media_usage",
        ["workspace_id", "provider", "video_id"],
    )
    op.add_column("job_sources", sa.Column("license_id", sa.String(length=64), nullable=True))
    op.add_column("job_sources", sa.Column("license_version", sa.String(length=32), nullable=True))


def downgrade():
    op.drop_column("job_sources", "license_version")
    op.drop_column("job_sources", "license_id")
    op.drop_index("ix_media_usage_workspace_provider_video", table_name="media_usage")
    op.drop_index("ix_media_usage_workspace_used_at", table_name="media_usage")
    op.drop_table("media_usage")
