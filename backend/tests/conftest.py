"""单元测试公共 Fixture（使用内存 SQLite 隔离每个测试用例）。"""

from collections.abc import Generator

import pytest
from sqlalchemy.orm import Session

from app.core.database import create_db_engine, create_session_factory, init_db


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """为每个单元测试提供全新、开启外键级联的内存 SQLite 会话。"""
    engine = create_db_engine("sqlite:///:memory:")
    init_db(engine)
    session_factory = create_session_factory(engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
