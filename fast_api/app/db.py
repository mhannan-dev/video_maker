"""Database URL handling, portable models, and connection lifecycle helpers."""
from contextlib import contextmanager
from datetime import datetime
import os
from pathlib import Path
import time
from typing import Iterator

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util.exc import CommandError
from dotenv import dotenv_values
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, create_engine, text
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.dialects.postgresql import JSONB

from pipeline.config import register_secrets
from pipeline.paths import PROJECT_ROOT

JSON_VALUE = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


class AssistantRequestRecord(Base):
    __tablename__ = "assistant_requests"
    __table_args__ = (Index("ix_assistant_requests_user_time", "user_hash", "requested_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    requested_at: Mapped[int] = mapped_column(Integer, nullable=False)


class JobRecord(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_workspace_created", "workspace_id", "created_at"),
        Index("ix_jobs_workspace_status", "workspace_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="RESTRICT"), nullable=True
    )
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(Text)
    options: Mapped[dict] = mapped_column(JSON_VALUE, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    steps: Mapped[dict] = mapped_column(JSON_VALUE, nullable=False)
    attempts: Mapped[list] = mapped_column(JSON_VALUE, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    failed_step: Mapped[str | None] = mapped_column(String(64))
    output_file: Mapped[str | None] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    resumable: Mapped[bool] = mapped_column(Boolean, nullable=False)
    queue_generation: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UserRecord(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("issuer", "subject", name="uq_users_issuer_subject"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    issuer: Mapped[str] = mapped_column(Text, nullable=False)
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str | None] = mapped_column(String(320))
    display_name: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WorkspaceRecord(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WorkspaceMemberRecord(Base):
    __tablename__ = "workspace_members"
    __table_args__ = (Index("ix_workspace_members_user", "user_id"),)

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SessionRecord(Base):
    __tablename__ = "sessions"
    __table_args__ = (Index("ix_sessions_user_workspace", "user_id", "workspace_id"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    csrf_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OIDCTransactionRecord(Base):
    __tablename__ = "oidc_transactions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    state_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    nonce: Mapped[str] = mapped_column(String(255), nullable=False)
    code_verifier: Mapped[str] = mapped_column(String(255), nullable=False)
    safe_return_to: Mapped[str] = mapped_column(String(2048), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LoginAttemptRecord(Base):
    __tablename__ = "login_attempts"
    __table_args__ = (Index("ix_login_attempts_ip_time", "ip_hash", "attempted_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ip_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class JobSourceRecord(Base):
    __tablename__ = "job_sources"
    __table_args__ = (
        UniqueConstraint("job_id", "scene", name="uq_job_sources_job_scene"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
    )
    scene: Mapped[int] = mapped_column(Integer, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    video_id: Mapped[str] = mapped_column(String(255), nullable=False)
    page_url: Mapped[str] = mapped_column(Text, nullable=False)
    author: Mapped[str] = mapped_column(Text, nullable=False)
    keyword: Mapped[str] = mapped_column(Text, nullable=False)
    file: Mapped[str | None] = mapped_column(String(255))
    license_url: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, server_default="video")
    model: Mapped[str | None] = mapped_column(String(255))
    generation_mode: Mapped[str | None] = mapped_column(String(16))
    license_id: Mapped[str | None] = mapped_column(String(64))
    license_version: Mapped[str | None] = mapped_column(String(32))


class MediaUsageRecord(Base):
    __tablename__ = "media_usage"
    __table_args__ = (
        Index("ix_media_usage_workspace_used_at", "workspace_id", "used_at"),
        Index("ix_media_usage_workspace_provider_video", "workspace_id", "provider", "video_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    job_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    video_id: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    signature: Mapped[dict] = mapped_column(JSON_VALUE, nullable=False)
    used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ProductionProjectRecord(Base):
    __tablename__ = "production_projects"
    __table_args__ = (Index("ix_production_projects_workspace_updated", "workspace_id", "updated_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    sheet: Mapped[dict] = mapped_column(JSON_VALUE, nullable=False)
    selected_title: Mapped[str | None] = mapped_column(String(200))
    checked_items: Mapped[list] = mapped_column(JSON_VALUE, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class YouTubeConnectionRecord(Base):
    __tablename__ = "youtube_connections"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    channel_id: Mapped[str] = mapped_column(String(128), nullable=False)
    channel_title: Mapped[str] = mapped_column(String(255), nullable=False)
    encrypted_credentials: Mapped[str] = mapped_column(Text, nullable=False)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class YouTubeOAuthTransactionRecord(Base):
    __tablename__ = "youtube_oauth_transactions"
    __table_args__ = (Index("ix_youtube_oauth_transactions_expires", "expires_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    state_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def resolve_database_url(project_root: Path | str | None = None) -> URL:
    root = Path(project_root or PROJECT_ROOT)
    values = {**dotenv_values(root / ".env"), **os.environ}
    raw_url = values.get("DATABASE_URL")
    if raw_url:
        try:
            url = make_url(str(raw_url))
        except (TypeError, ValueError):
            raise ValueError("DATABASE_URL is invalid") from None
        if url.drivername == "postgresql":
            url = url.set(drivername="postgresql+psycopg")
    else:
        try:
            port = int(values.get("DB_PORT") or "55432")
        except ValueError:
            raise ValueError("DB_PORT must be an integer") from None
        url = URL.create(
            "postgresql+psycopg",
            username=values.get("POSTGRES_USER") or "video_maker",
            password=values.get("POSTGRES_PASSWORD") or "video_maker",
            host="127.0.0.1",
            port=port,
            database=values.get("POSTGRES_DB") or "video_maker",
        )
    if url.password:
        register_secrets((url.password,))
    return url


def make_engine(url: URL | str | None = None, project_root: Path | str | None = None) -> Engine:
    target = make_url(url) if isinstance(url, str) else url
    if target is None:
        target = resolve_database_url(project_root)
    if target.password:
        register_secrets((target.password,))
    options = {"pool_pre_ping":True}
    if target.drivername.startswith("postgresql"):
        options["connect_args"] = {
            "connect_timeout":2,
            "options":"-c statement_timeout=2000",
        }
    return create_engine(target, **options)


def _database_target(url: URL) -> str:
    if url.host:
        return f"{url.host}:{url.port or 5432}/{url.database or ''}"
    return str(url.database or "local database")


def wait_for_database(engine: Engine, timeout: float = 30) -> None:
    deadline = time.monotonic() + max(timeout, 0)
    while True:
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return
        except SQLAlchemyError:
            if time.monotonic() >= deadline:
                target = _database_target(engine.url)
                raise RuntimeError(
                    f"Database not reachable at {target}. "
                    "Start it with: docker compose up -d db"
                ) from None
            time.sleep(min(0.25, deadline - time.monotonic()))


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        with session.begin():
            yield session


def persist_job_record(engine: Engine, values: dict, insert_only: bool = False) -> bool:
    if engine.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif engine.dialect.name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        raise RuntimeError(f"Unsupported database dialect: {engine.dialect.name}")
    statement = insert(JobRecord).values(**values)
    if insert_only:
        statement = statement.on_conflict_do_nothing(index_elements=["id"])
    else:
        updates = {key: getattr(statement.excluded, key) for key in values if key != "id"}
        statement = statement.on_conflict_do_update(index_elements=["id"], set_=updates)
    with engine.begin() as connection:
        result = connection.execute(statement)
    return result.rowcount == 1


def alembic_config(connection=None) -> Config:
    config = Config(str(Path(__file__).with_name("alembic.ini")))
    if connection is not None:
        config.attributes["connection"] = connection
    return config


def upgrade_to_head(engine: Engine) -> None:
    config = alembic_config()
    script = ScriptDirectory.from_config(config)
    with engine.begin() as connection:
        current = MigrationContext.configure(connection).get_current_revision()
        if current is not None:
            try:
                known = script.get_revision(current)
            except CommandError:
                known = None
            if known is None:
                raise RuntimeError(f"Unknown database schema revision: {current}")
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def main(argv=None) -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Database administration for the local video studio.")
    parser.add_argument("command", choices=("import-files",))
    args = parser.parse_args(argv)
    if args.command == "import-files":
        from .jobs import JobStore

        engine = make_engine()
        try:
            wait_for_database(engine)
            upgrade_to_head(engine)
            count = JobStore(PROJECT_ROOT, engine).import_files()
            print(f"Imported {count} job records.")
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
