"""Let people pick a person (face and hair) separately from the hat."""

import sqlalchemy as sa
from alembic import op

revision = "f3a9c2person"
down_revision = "d71e4fguestread"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("person_id", sa.String(length=30), nullable=True))


def downgrade():
    op.drop_column("users", "person_id")
