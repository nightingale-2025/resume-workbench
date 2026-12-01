"""SQLAlchemy 数据库引擎与会话管理模块。"""

from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "resume_workbench.db"


class Base(DeclarativeBase):
    """所有 ORM 实体的声明式基类。"""


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    """在每个 SQLite 连接建立时显式开启外键级联约束。"""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_db_engine(database_url: str | None = None) -> Engine:
    """创建数据库引擎并自动注册 SQLite 外键钩子。

    Args:
        database_url: 数据库连接串；为空时默认使用本地 SQLite 文件。

    Returns:
        初始化完成的 SQLAlchemy Engine 对象。
    """
    url = database_url or f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args, future=True)

    if url.startswith("sqlite"):
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """基于指定引擎创建 Session 工厂。"""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(engine: Engine) -> None:
    """创建所有已注册的 ORM 数据表，并对已有 SQLite 库执行轻量兼容列迁移。"""
    import app.models.entities  # noqa: F401 - 确保实体元数据已注册

    Base.metadata.create_all(bind=engine)

    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(user_profile)")).fetchall()
            }
            if "avatar_data_url" not in cols:
                conn.execute(
                    text(
                        "ALTER TABLE user_profile "
                        "ADD COLUMN avatar_data_url TEXT NOT NULL DEFAULT ''"
                    )
                )


def get_session_generator(
    session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    """提供给依赖注入或上下文管理使用的会话生成器。"""
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
