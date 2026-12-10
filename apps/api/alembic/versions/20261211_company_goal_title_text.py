"""상위 목표 이름의 글자수 제한(200자)을 없앤다. 이름 칸을 길이 제한 없는 Text로 바꾼다."""

import sqlalchemy as sa
from alembic import op

revision = "c3e1cgoaltitle"
down_revision = "b5c1flowerread"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("company_goals", schema=None) as batch_op:
        batch_op.alter_column(
            "title", existing_type=sa.String(length=200), type_=sa.Text(), existing_nullable=False
        )


def downgrade():
    with op.batch_alter_table("company_goals", schema=None) as batch_op:
        batch_op.alter_column(
            "title", existing_type=sa.Text(), type_=sa.String(length=200), existing_nullable=False
        )
