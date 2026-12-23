from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.actor import Actor, MediaActor
from app.models.media import Media
from app.schemas.tmdb import CastData, PersonDetails


def sync_media_actors(db: Session, media: Media, cast: list[CastData]) -> None:
    db.flush()
    credits = {
        credit["person_id"]: credit
        for credit in reversed(cast)
        if "person_id" in credit and 0 < credit["person_id"] <= 2147483647
    }
    actors = {actor.id: actor for actor in db.scalars(select(Actor).where(Actor.id.in_(credits)))}
    for person_id, credit in credits.items():
        actor = actors.get(person_id)
        if actor is None:
            db.add(Actor(id=person_id, name=credit["name"], profile_path=credit["profile_path"]))
        elif not actor.details_loaded:
            actor.name = credit["name"]
            actor.profile_path = credit["profile_path"]

    db.flush()
    db.execute(delete(MediaActor).where(MediaActor.media_id == media.id))
    db.add_all(MediaActor(media_id=media.id, actor_id=person_id) for person_id in credits)


def save_person_details(db: Session, person: PersonDetails) -> Actor:
    actor = db.get(Actor, person.id)
    if actor is None:
        actor = Actor(id=person.id, name=person.name)
        db.add(actor)
    actor.name = person.name
    actor.profile_path = person.profile_path
    actor.biography = person.biography
    actor.birthday = person.birthday
    actor.deathday = person.deathday
    actor.place_of_birth = person.place_of_birth
    actor.known_for_department = person.known_for_department
    actor.details_loaded = True
    db.commit()
    db.refresh(actor)
    return actor
