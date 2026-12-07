"""Village guestbook."""

import sqlalchemy as sa
from alembic import op

revision = "e91a71guestbook"
down_revision = "be00ac253e8e"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "guestbook_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("text", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_guestbook_entries_owner_id", "guestbook_entries", ["owner_id"])


def downgrade():
    op.drop_table("guestbook_entries")
