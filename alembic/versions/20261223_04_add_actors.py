"""Store actors and their links to library media."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import context, op

revision: str = "20261223_04"
down_revision: str | None = "20261223_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if context.is_offline_mode():
        raise RuntimeError("The actor migration requires an online database connection to backfill existing cast.")

    op.create_table(
        "actors",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("profile_path", sa.Text()),
        sa.Column("biography", sa.Text()),
        sa.Column("birthday", sa.Text()),
        sa.Column("deathday", sa.Text()),
        sa.Column("place_of_birth", sa.Text()),
        sa.Column("known_for_department", sa.Text()),
        sa.Column("details_loaded", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "media_actors",
        sa.Column("media_id", sa.Integer(), sa.ForeignKey("media.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("actors.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_index("ix_media_actors_actor_id", "media_actors", ["actor_id"])
    media = sa.table("media", sa.column("id", sa.Integer()), sa.column("cast_members", sa.JSON()))
    actors = sa.table(
        "actors", sa.column("id", sa.Integer()), sa.column("name", sa.Text()), sa.column("profile_path", sa.Text())
    )
    links = sa.table("media_actors", sa.column("media_id", sa.Integer()), sa.column("actor_id", sa.Integer()))
    actor_rows: dict[int, dict[str, object]] = {}
    link_rows: set[tuple[int, int]] = set()
    connection = op.get_bind()
    for media_id, cast in connection.execute(sa.select(media.c.id, media.c.cast_members)):
        if not isinstance(cast, list):
            continue
        for credit in cast:
            if not isinstance(credit, dict):
                continue
            person_id = credit.get("person_id")
            name = credit.get("name")
            if type(person_id) is not int or not 0 < person_id <= 2147483647 or not isinstance(name, str) or not name:
                continue
            profile_path = credit.get("profile_path")
            actor_rows.setdefault(
                person_id,
                {
                    "id": person_id,
                    "name": name,
                    "profile_path": profile_path if isinstance(profile_path, str) else None,
                },
            )
            link_rows.add((media_id, person_id))
    if actor_rows:
        connection.execute(actors.insert(), list(actor_rows.values()))
    if link_rows:
        connection.execute(
            links.insert(), [{"media_id": media_id, "actor_id": actor_id} for media_id, actor_id in link_rows]
        )


def downgrade() -> None:
    op.drop_table("media_actors")
    op.drop_table("actors")
