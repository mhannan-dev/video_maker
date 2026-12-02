"""Idempotent development-only data seeders."""
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .auth import DEV_ISSUER, DEV_SUBJECT
from .db import UserRecord, WorkspaceMemberRecord, WorkspaceRecord

DEV_EMAIL = "dev@example.test"
DEV_DISPLAY_NAME = "Local demo user"
DEV_WORKSPACE_ID = str(uuid5(NAMESPACE_URL, f"{DEV_ISSUER}:{DEV_SUBJECT}:workspace"))


class DevQuickLoginSeeder:
    def seed(self, engine: Engine) -> tuple[UserRecord, WorkspaceRecord]:
        now = datetime.now(timezone.utc)
        with Session(engine, expire_on_commit=False) as session, session.begin():
            user = session.scalar(
                select(UserRecord).where(
                    UserRecord.issuer == DEV_ISSUER,
                    UserRecord.subject == DEV_SUBJECT,
                )
            )
            if user is None:
                user = UserRecord(
                    id=str(uuid5(NAMESPACE_URL, f"{DEV_ISSUER}:{DEV_SUBJECT}:user")),
                    issuer=DEV_ISSUER,
                    subject=DEV_SUBJECT,
                    email=DEV_EMAIL,
                    display_name=DEV_DISPLAY_NAME,
                    created_at=now,
                    updated_at=now,
                )
                session.add(user)
                session.flush()

            workspace = session.get(WorkspaceRecord, DEV_WORKSPACE_ID)
            if workspace is None:
                workspace = WorkspaceRecord(
                    id=DEV_WORKSPACE_ID,
                    name="My workspace",
                    created_at=now,
                )
                session.add(workspace)
                session.flush()

            membership = session.get(
                WorkspaceMemberRecord, (workspace.id, user.id)
            )
            if membership is None:
                session.add(WorkspaceMemberRecord(
                    workspace_id=workspace.id,
                    user_id=user.id,
                    role="owner",
                    created_at=now,
                ))
            session.flush()
            return user, workspace
