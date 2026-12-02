"""Idempotent development-only data seeders.

The seed accounts are synthetic identities for local development and tests. They
are only reachable through the guarded quick-login routes, have no password, and
the client can choose one only by its fixed ``key``; it never supplies identity
fields itself.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .auth import DEV_ISSUER, DEV_SUBJECT
from .db import UserRecord, WorkspaceMemberRecord, WorkspaceRecord


@dataclass(frozen=True)
class SeedAccount:
    key: str
    subject: str
    email: str
    display_name: str
    workspace_name: str
    description: str

    @property
    def user_id(self) -> str:
        return str(uuid5(NAMESPACE_URL, f"{DEV_ISSUER}:{self.subject}:user"))

    @property
    def workspace_id(self) -> str:
        return str(uuid5(NAMESPACE_URL, f"{DEV_ISSUER}:{self.subject}:workspace"))

    def public(self) -> dict:
        return {
            "key": self.key,
            "display_name": self.display_name,
            "email": self.email,
            "workspace_name": self.workspace_name,
            "description": self.description,
        }


DEFAULT_SEED_ACCOUNT = "demo"
SEED_ACCOUNTS: tuple[SeedAccount, ...] = (
    SeedAccount(
        key="demo",
        subject=DEV_SUBJECT,
        email="dev@yopmail.com",
        display_name="Local demo user",
        workspace_name="My workspace",
        description="Default personal studio for everyday local testing.",
    ),
    SeedAccount(
        key="bangla",
        subject="quick-login-bangla",
        email="bangla.creator@yopmail.com",
        display_name="Bangla creator",
        workspace_name="বাংলা স্টুডিও",
        description="A separate workspace for testing Bangla videos.",
    ),
    SeedAccount(
        key="tenant-b",
        subject="quick-login-tenant-b",
        email="tenant.b@yopmail.com",
        display_name="Second tenant",
        workspace_name="Second workspace",
        description="Another account, to check workspaces can't see each other's jobs.",
    ),
)
SEED_ACCOUNTS_BY_KEY = {account.key: account for account in SEED_ACCOUNTS}

_default = SEED_ACCOUNTS_BY_KEY[DEFAULT_SEED_ACCOUNT]
DEV_EMAIL = _default.email
DEV_DISPLAY_NAME = _default.display_name
DEV_WORKSPACE_ID = _default.workspace_id


class DevQuickLoginSeeder:
    def accounts(self) -> list[dict]:
        return [account.public() for account in SEED_ACCOUNTS]

    def seed(self, engine: Engine, key: str = DEFAULT_SEED_ACCOUNT) -> tuple[UserRecord, WorkspaceRecord]:
        account = SEED_ACCOUNTS_BY_KEY.get(key)
        if account is None:
            raise KeyError(key)
        now = datetime.now(timezone.utc)
        with Session(engine, expire_on_commit=False) as session, session.begin():
            user = session.scalar(
                select(UserRecord).where(
                    UserRecord.issuer == DEV_ISSUER,
                    UserRecord.subject == account.subject,
                )
            )
            if user is None:
                user = UserRecord(
                    id=account.user_id,
                    issuer=DEV_ISSUER,
                    subject=account.subject,
                    email=account.email,
                    display_name=account.display_name,
                    created_at=now,
                    updated_at=now,
                )
                session.add(user)
                session.flush()
            elif user.email != account.email:
                # Keep existing development identities current when seed emails change.
                user.email = account.email
                user.updated_at = now

            workspace = session.get(WorkspaceRecord, account.workspace_id)
            if workspace is None:
                workspace = WorkspaceRecord(
                    id=account.workspace_id,
                    name=account.workspace_name,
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
