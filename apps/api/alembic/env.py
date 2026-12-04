from logging.config import fileConfig

from alembic import context

import app.models  # noqa: F401  모든 모델을 metadata에 등록
from app.core.config import settings
from app.core.db import Base, make_engine

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
# URL은 alembic.ini가 아니라 앱 설정(DATABASE_URL)에서 가져온다.
# 테스트처럼 호출하는 쪽이 URL을 지정했으면 그것을 쓴다.
db_url = config.attributes.get("database_url", settings.database_url)
is_sqlite = db_url.startswith("sqlite")


def run_migrations_offline() -> None:
    context.configure(
        url=db_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=is_sqlite,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = make_engine(db_url)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=is_sqlite,  # SQLite는 ALTER TABLE 지원이 제한적이다.
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
