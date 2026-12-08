"""journal_items.parent_text, goal_aliases (상위 프로젝트 이름 → 목표 별칭)"""

import sqlalchemy as sa
from alembic import op

revision = "f3c1goalalias"
down_revision = "e91a71guestbook"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("journal_items") as batch:
        batch.add_column(sa.Column("parent_text", sa.String(200), nullable=True))
    op.create_table(
        "goal_aliases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "goal_id", sa.Integer(), sa.ForeignKey("goals.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("key", sa.String(200), nullable=False),
        sa.Column("text", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "key"),
    )
    op.create_index("ix_goal_aliases_user_id", "goal_aliases", ["user_id"])


def downgrade():
    op.drop_index("ix_goal_aliases_user_id", table_name="goal_aliases")
    op.drop_table("goal_aliases")
    with op.batch_alter_table("journal_items") as batch:
        batch.drop_column("parent_text")
