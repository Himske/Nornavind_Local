"""Store cast and TV season metadata."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261223_03"
down_revision: str | None = "20261223_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("media", sa.Column("cast_members", sa.JSON(), nullable=True))
    op.add_column("media", sa.Column("seasons", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("media", "seasons")
    op.drop_column("media", "cast_members")
