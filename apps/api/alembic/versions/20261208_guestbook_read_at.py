"""Track whether the village owner has read each guestbook entry."""

import sqlalchemy as sa
from alembic import op

revision = "d71e4fguestread"
down_revision = "e91a71guestbook"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("guestbook_entries", sa.Column("read_at", sa.DateTime(), nullable=True))
    # 배포 전 포스트잇을 새 알림으로 다시 띄우지 않는다.
    op.execute("UPDATE guestbook_entries SET read_at = CURRENT_TIMESTAMP WHERE read_at IS NULL")


def downgrade():
    op.drop_column("guestbook_entries", "read_at")
