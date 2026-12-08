from collections.abc import Iterator

from sqlalchemy import MetaData, create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

# 제약 조건 이름을 고정해 두어야 Alembic 마이그레이션이 DB마다 같게 나온다.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def make_engine(url: str) -> Engine:
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args)
    if url.startswith("sqlite"):
        # SQLite는 기본으로 외래 키 제약을 검사하지 않는다.
        @event.listens_for(engine, "connect")
        def _enable_fk(dbapi_conn, _record) -> None:
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
            # API·리포트 스케줄러·동의 직후 일지 분석(백그라운드)이 같은 파일에 쓴다.
            # WAL은 읽기가 쓰기를 기다리지 않게 하고, busy_timeout은 잠깐 겹친 쓰기를
            # 'database is locked' 오류 대신 기다리게 한다.
            dbapi_conn.execute("PRAGMA busy_timeout=10000")
            if ":memory:" not in url:
                dbapi_conn.execute("PRAGMA journal_mode=WAL")

    return engine


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI 의존성: 요청마다 세션을 열고 닫는다."""
    with SessionLocal() as session:
        yield session
