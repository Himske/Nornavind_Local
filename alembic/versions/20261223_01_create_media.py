"""Create the media table."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261223_01"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "media",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("media_type", sa.String(5), nullable=False),
        sa.Column("tmdb_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("overview", sa.Text(), nullable=False),
        sa.Column("release_date", sa.Date(), nullable=True),
        sa.Column("genres", sa.String(500), nullable=False),
        sa.Column("runtime", sa.Integer(), nullable=True),
        sa.Column("number_of_seasons", sa.Integer(), nullable=True),
        sa.Column("poster_path", sa.String(255), nullable=False),
        sa.Column("folder", sa.Text(), nullable=False),
        sa.UniqueConstraint("media_type", "tmdb_id", name="uq_media_type_tmdb_id"),
    )


def downgrade() -> None:
    op.drop_table("media")
