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
        if is_sqlite:
            # batch 마이그레이션은 테이블을 새로 만들고 옛 테이블을 지운다. 외래 키 검사가 켜져
            # 있으면 다른 테이블이 가리키는 테이블(users 등)을 지울 수 없어서, 마이그레이션
            # 동안만 끄고 끝난 뒤 깨진 참조가 없는지 확인한다. (트랜잭션 밖에서만 바뀐다)
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=is_sqlite,  # SQLite는 ALTER TABLE 지원이 제한적이다.
        )
        with context.begin_transaction():
            context.run_migrations()
        if is_sqlite:
            broken = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
            if broken:
                raise RuntimeError(f"마이그레이션 후 깨진 외래 키가 있습니다: {broken[:5]}")


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
