import hashlib
import re
from dataclasses import dataclass

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.presentations.models import Presentation

MAX_TITLE = 200


@dataclass(frozen=True)
class Owner:
    """Who a presentation belongs to: a registered user, or an anonymous visitor."""

    user_id: int | None = None
    visitor_hash: str | None = None


def owner_for(user_id: int | None, visitor_token: str | None) -> Owner:
    if user_id is not None:
        return Owner(user_id=user_id)
    return Owner(visitor_hash=visitor_hash(visitor_token) if visitor_token else None)


def visitor_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def limit_for(owner: Owner) -> int:
    if owner.user_id is not None:
        return settings.presentations_user_limit
    return settings.presentations_anonymous_limit


def used_count(db: Session, owner: Owner) -> int:
    if not _has_identity(owner):
        return 0
    return db.scalar(select(func.count(Presentation.id)).where(_owned_by(owner))) or 0


def list_for(db: Session, owner: Owner) -> list[Presentation]:
    if not _has_identity(owner):
        return []
    return list(
        db.scalars(
            select(Presentation)
            .where(_owned_by(owner))
            .order_by(Presentation.id.desc())
        )
    )


def get_for(db: Session, owner: Owner, presentation_id: int) -> Presentation | None:
    if not _has_identity(owner):
        return None
    return db.scalar(
        select(Presentation).where(Presentation.id == presentation_id, _owned_by(owner))
    )


def save(db: Session, owner: Owner, title: str, data: bytes) -> Presentation:
    presentation = Presentation(
        user_id=owner.user_id,
        visitor_hash=owner.visitor_hash,
        title=title[:MAX_TITLE],
        data=data,
    )
    db.add(presentation)
    db.commit()
    return presentation


def download_name(title: str) -> str:
    # \w keeps letters from any alphabet, so a title in another language stays readable.
    words = "-".join(re.findall(r"\w+", title))
    return f"{words[:80] or 'presentation'}.pptx"


def _has_identity(owner: Owner) -> bool:
    return owner.user_id is not None or owner.visitor_hash is not None


def _owned_by(owner: Owner) -> ColumnElement[bool]:
    # Callers check _has_identity first, so `visitor_hash == None` is never built.
    if owner.user_id is not None:
        return Presentation.user_id == owner.user_id
    return Presentation.visitor_hash == owner.visitor_hash
