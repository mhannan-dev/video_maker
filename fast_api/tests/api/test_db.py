from datetime import datetime, timezone
import json

from alembic import command
import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import (
    Base,
    JobRecord,
    JobSourceRecord,
    alembic_config,
    make_engine,
    resolve_database_url,
    upgrade_to_head,
    wait_for_database,
)
from pipeline.config import redact


def test_portable_models_round_trip_json_on_sqlite():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(JobRecord(
            id="20261201-120000_example",
            topic="Example",
            options={"format":"vertical"},
            status="queued",
            steps={"script":"pending"},
            attempts=[],
            source="ui",
            resumable=True,
            queue_generation=1,
            created_at=datetime(2026, 12, 1, 12, tzinfo=timezone.utc),
            updated_at=datetime(2026, 12, 1, 12, tzinfo=timezone.utc),
        ))
        session.flush()
        session.add(JobSourceRecord(
            job_id="20261201-120000_example",
            scene=1,
            provider="pexels",
            video_id="123",
            page_url="https://example.test/clip",
            author="Creator",
            keyword="ocean",
            license_url="https://example.test/license",
        ))
        session.commit()
        job = session.get(JobRecord, "20261201-120000_example")
        source = session.scalar(select(JobSourceRecord))
    assert job.options == {"format":"vertical"}
    assert source.license_url == "https://example.test/license"
    engine.dispose()


def test_database_url_uses_parts_and_hides_registers_password(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for key in ("DATABASE_URL", "POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB", "DB_PORT"):
        monkeypatch.delenv(key, raising=False)
    password = "db-secret:p@ss"
    (tmp_path / ".env").write_text(
        f"POSTGRES_USER=writer\nPOSTGRES_PASSWORD={password}\nPOSTGRES_DB=studio\nDB_PORT=55435\n",
        encoding="utf-8",
    )
    url = resolve_database_url(tmp_path)
    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.password, url.host, url.port, url.database) == (
        "writer", password, "127.0.0.1", 55435, "studio"
    )
    rendered = url.render_as_string(hide_password=True)
    assert password not in rendered and "127.0.0.1:55435/studio" in rendered
    assert redact(f"connection failed: {password}") == "connection failed: [REDACTED]"


def test_database_url_override_is_used(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://writer:secret@dbhost:55432/studio")
    url = resolve_database_url(tmp_path)
    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.password, url.host, url.database) == (
        "writer", "secret", "dbhost", "studio"
    )
    engine = make_engine(url)
    assert engine.url.password == "secret"
    engine.dispose()


def test_wait_for_database_success_and_password_safe_failure():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    wait_for_database(engine, timeout=0)
    engine.dispose()

    unavailable = create_engine(
        "postgresql+psycopg://writer:never-log-me@127.0.0.1:1/studio",
        connect_args={"connect_timeout":1},
    )
    with pytest.raises(RuntimeError) as error:
        wait_for_database(unavailable, timeout=0)
    message = str(error.value)
    assert "127.0.0.1:1/studio" in message
    assert "docker compose up -d db" in message
    assert "never-log-me" not in message
    unavailable.dispose()


def test_migration_creates_tables_and_second_upgrade_is_noop():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    upgrade_to_head(engine)
    assert {"jobs", "job_sources", "alembic_version"} <= set(inspect(engine).get_table_names())
    with engine.connect() as connection:
        version_before = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
    upgrade_to_head(engine)
    with engine.connect() as connection:
        version_after = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
        assert version_before == version_after == "0006_youtube_studio"
    engine.dispose()


def test_auth_migration_preserves_existing_jobs_and_sources():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    created = datetime.now(timezone.utc)
    with engine.begin() as connection:
        config = alembic_config(connection)
        command.upgrade(config, "0001_create_job_tables")
        connection.execute(
            text("""
                INSERT INTO jobs (
                    id, topic, title, options, status, steps, attempts, error,
                    failed_step, output_file, source, resumable, queue_generation,
                    created_at, updated_at
                ) VALUES (
                    :id, :topic, NULL, :options, 'succeeded', :steps, :attempts,
                    NULL, NULL, 'old.mp4', 'ui', 1, 1, :created, :updated
                )
            """),
            {
                "id": "20261202-120000_legacy",
                "topic": "Legacy job",
                "options": json.dumps({"duration": 15}),
                "steps": json.dumps({"render": "done"}),
                "attempts": json.dumps([]),
                "created": created,
                "updated": created,
            },
        )
        connection.execute(
            text("""
                INSERT INTO job_sources (
                    job_id, scene, provider, video_id, page_url, author, keyword
                ) VALUES (
                    :job_id, 1, 'pexels', 'clip-1', 'https://example.test/clip',
                    'Creator', 'forest'
                )
            """),
            {"job_id": "20261202-120000_legacy"},
        )

        command.upgrade(config, "head")
        assert connection.exec_driver_sql(
            "SELECT workspace_id FROM jobs WHERE id = '20261202-120000_legacy'"
        ).scalar_one() is None
        assert connection.exec_driver_sql(
            "SELECT job_id FROM job_sources WHERE job_id = '20261202-120000_legacy'"
        ).scalar_one() == "20261202-120000_legacy"

        command.downgrade(config, "0001_create_job_tables")
        assert connection.exec_driver_sql(
            "SELECT topic FROM jobs WHERE id = '20261202-120000_legacy'"
        ).scalar_one() == "Legacy job"
        assert connection.exec_driver_sql(
            "SELECT video_id FROM job_sources WHERE job_id = '20261202-120000_legacy'"
        ).scalar_one() == "clip-1"
    engine.dispose()


def test_migration_refuses_unknown_revision():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        connection.exec_driver_sql("INSERT INTO alembic_version VALUES ('future_revision')")
    with pytest.raises(RuntimeError, match="Unknown database schema revision"):
        upgrade_to_head(engine)
    engine.dispose()


def test_source_kind_migration_keeps_rows_as_videos_and_downgrades():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    created = datetime.now(timezone.utc)
    with engine.begin() as connection:
        config = alembic_config(connection)
        command.upgrade(config, "0002_add_auth_tenancy")
        connection.execute(text("""
            INSERT INTO jobs (id, topic, options, status, steps, attempts, source, resumable,
                              queue_generation, created_at, updated_at)
            VALUES ('20261204-120000_kind', 'Kind', '{}', 'succeeded', '{}', '[]', 'ui', 1, 1, :at, :at)
        """), {"at": created})
        connection.execute(text("""
            INSERT INTO job_sources (job_id, scene, provider, video_id, page_url, author, keyword)
            VALUES ('20261204-120000_kind', 1, 'pexels', '1', 'https://example.test/1', 'Creator', 'ocean')
        """))
        command.upgrade(config, "0003_add_source_kind")
        assert connection.exec_driver_sql("SELECT kind FROM job_sources").scalar_one() == "video"
        command.downgrade(config, "0002_add_auth_tenancy")
        assert "kind" not in {column["name"] for column in inspect(connection).get_columns("job_sources")}
        assert connection.exec_driver_sql("SELECT video_id FROM job_sources").scalar_one() == "1"
    engine.dispose()


def test_ai_source_metadata_migration_preserves_existing_rows_and_downgrades():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    created = datetime.now(timezone.utc)
    with engine.begin() as connection:
        config = alembic_config(connection)
        command.upgrade(config, "0003_add_source_kind")
        connection.execute(text("""
            INSERT INTO jobs (id, topic, options, status, steps, attempts, source, resumable,
                              queue_generation, created_at, updated_at)
            VALUES ('20261204-120000_ai', 'AI', '{}', 'succeeded', '{}', '[]', 'ui', 1, 1, :at, :at)
        """), {"at": created})
        connection.execute(text("""
            INSERT INTO job_sources (job_id, scene, provider, video_id, page_url, author, keyword, kind)
            VALUES ('20261204-120000_ai', 1, 'pexels', '1', 'https://example.test/1', 'Creator', 'ocean', 'video')
        """))
        command.upgrade(config, "head")
        assert connection.execute(text("SELECT model, generation_mode FROM job_sources")).one() == (None, None)
        columns = {column["name"] for column in inspect(connection).get_columns("job_sources")}
        assert {"model", "generation_mode"} <= columns
        command.downgrade(config, "0003_add_source_kind")
        columns = {column["name"] for column in inspect(connection).get_columns("job_sources")}
        assert "model" not in columns and "generation_mode" not in columns
        assert connection.exec_driver_sql("SELECT video_id FROM job_sources").scalar_one() == "1"
    engine.dispose()


def test_media_usage_and_licence_migration_upgrades_and_downgrades():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    with engine.begin() as connection:
        config = alembic_config(connection)
        command.upgrade(config, "0004_add_ai_source_metadata")
        command.upgrade(config, "0005_media_usage_and_licences")
        assert "media_usage" in inspect(connection).get_table_names()
        columns = {column["name"] for column in inspect(connection).get_columns("job_sources")}
        assert {"license_id", "license_version"} <= columns
        indexes = {index["name"] for index in inspect(connection).get_indexes("media_usage")}
        assert {"ix_media_usage_workspace_used_at", "ix_media_usage_workspace_provider_video"} <= indexes

        command.downgrade(config, "0004_add_ai_source_metadata")
        assert "media_usage" not in inspect(connection).get_table_names()
        columns = {column["name"] for column in inspect(connection).get_columns("job_sources")}
        assert "license_id" not in columns and "license_version" not in columns
    engine.dispose()


def test_youtube_studio_migration_upgrades_and_downgrades():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    with engine.begin() as connection:
        config = alembic_config(connection)
        command.upgrade(config, "0005_media_usage_and_licences")
        command.upgrade(config, "0006_youtube_studio")
        tables = set(inspect(connection).get_table_names())
        assert {"production_projects", "youtube_connections", "youtube_oauth_transactions"} <= tables
        project_indexes = {item["name"] for item in inspect(connection).get_indexes("production_projects")}
        assert "ix_production_projects_workspace_updated" in project_indexes

        command.downgrade(config, "0005_media_usage_and_licences")
        tables = set(inspect(connection).get_table_names())
        assert not {"production_projects", "youtube_connections", "youtube_oauth_transactions"} & tables
        assert "media_usage" in tables
    engine.dispose()
