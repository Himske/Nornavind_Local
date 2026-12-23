"""Add a backdrop path to media records."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261223_02"
down_revision: str | None = "20261223_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("media", sa.Column("backdrop_path", sa.String(255), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("media") as batch_op:
        batch_op.drop_column("backdrop_path")
