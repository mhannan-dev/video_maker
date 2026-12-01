import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from app.db import upgrade_to_head


@pytest.fixture
def database_engine() -> Engine:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread":False},
        poolclass=StaticPool,
    )
    upgrade_to_head(engine)
    yield engine
    engine.dispose()
