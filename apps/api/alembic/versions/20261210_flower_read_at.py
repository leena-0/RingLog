"""우체통 '소식'에 받은 꽃 알림을 띄우려고 꽃마다 읽은 시각을 둔다."""

import sqlalchemy as sa
from alembic import op

revision = "b5c1flowerread"
down_revision = "a7d2mergeperson"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("flowers", sa.Column("read_at", sa.DateTime(), nullable=True))
    # 배포 전에 핀 꽃을 새 알림으로 한꺼번에 띄우지 않는다.
    op.execute("UPDATE flowers SET read_at = CURRENT_TIMESTAMP WHERE read_at IS NULL")


def downgrade():
    op.drop_column("flowers", "read_at")
