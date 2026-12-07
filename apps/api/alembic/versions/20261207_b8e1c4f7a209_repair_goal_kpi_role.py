"""Repair goal KPI roles in databases created before the role refactor.

Revision ID: b8e1c4f7a209
Revises: 030723d1522a
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b8e1c4f7a209"
down_revision: str | Sequence[str] | None = "030723d1522a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    role_exists = any(c["name"] == "role" for c in inspector.get_columns("goal_kpis"))
    kind_exists = any(c["name"] == "kind" for c in inspector.get_columns("goals"))

    if not role_exists:
        if not kind_exists:
            raise RuntimeError("goal_kpis.role과 goals.kind가 모두 없어 역할을 복원할 수 없습니다")
        # 이전 DB는 목표에 kind가 있었다. 각 연결에 그 종류를 옮긴다.
        with op.batch_alter_table("goal_kpis") as batch:
            batch.add_column(sa.Column("role", sa.String(length=20), nullable=True))
        bind.execute(sa.text("UPDATE goal_kpis SET role = 'contribution'"))
        bind.execute(
            sa.text(
                "UPDATE goal_kpis SET role = 'measured' "
                "WHERE goal_id IN (SELECT id FROM goals WHERE kind = 'quantitative')"
            )
        )
        with op.batch_alter_table("goal_kpis") as batch:
            batch.alter_column("role", existing_type=sa.String(length=20), nullable=False)

    if kind_exists:
        with op.batch_alter_table("goals") as batch:
            batch.drop_column("kind")


def downgrade() -> None:
    # 이전 리비전의 정상 스키마도 role이 있고 kind가 없다. 복구된 구조를 유지한다.
    pass
