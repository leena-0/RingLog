"""merge report and mvp heads

Revision ID: 58f75fda414a
Revises: b8e1c4f7a209, f00e7b0c46df
Create Date: 2026-12-07 22:33:05.379447

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "58f75fda414a"
down_revision: str | Sequence[str] | None = ("b8e1c4f7a209", "f00e7b0c46df")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
