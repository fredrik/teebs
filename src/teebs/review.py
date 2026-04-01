"""Review workflow — accept/reject pending changes."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from teebs.db.orm import PendingChange
from teebs.merge import merge_entity

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


def list_pending(session: Session) -> list[PendingChange]:
    """List all pending changes, ordered by entity then field."""
    return list(
        session.execute(
            select(PendingChange)
            .options(joinedload(PendingChange.source))
            .where(PendingChange.status == "pending")
            .order_by(
                PendingChange.entity_type,
                PendingChange.entity_id,
                PendingChange.field,
            )
        )
        .unique()
        .scalars()
        .all()
    )


def accept_change(session: Session, change: PendingChange, *, reviewer: str = "user") -> None:
    """Accept a pending change and trigger merge."""
    change.status = "accepted"
    change.reviewed_at = time.time()
    change.reviewed_by = reviewer
    session.flush()

    merge_entity(session, change.entity_type, change.entity_id)


def reject_change(_session: Session, change: PendingChange, *, reviewer: str = "user") -> None:
    """Reject a pending change."""
    change.status = "rejected"
    change.reviewed_at = time.time()
    change.reviewed_by = reviewer


def accept_all(session: Session, *, reviewer: str = "user") -> int:
    """Accept all pending changes. Returns count accepted."""
    pending = list_pending(session)
    # Group by entity to merge once per entity.
    entities: set[tuple[str, int]] = set()
    for change in pending:
        change.status = "accepted"
        change.reviewed_at = time.time()
        change.reviewed_by = reviewer
        entities.add((change.entity_type, change.entity_id))

    session.flush()

    for entity_type, entity_id in entities:
        merge_entity(session, entity_type, entity_id)

    return len(pending)


def reject_all(session: Session, *, reviewer: str = "user") -> int:
    """Reject all pending changes. Returns count rejected."""
    pending = list_pending(session)
    for change in pending:
        change.status = "rejected"
        change.reviewed_at = time.time()
        change.reviewed_by = reviewer
    return len(pending)


def get_pending_by_id(session: Session, change_id: int) -> PendingChange | None:
    """Get a single pending change by ID."""
    return session.execute(
        select(PendingChange)
        .options(joinedload(PendingChange.source))
        .where(PendingChange.id == change_id)
    ).scalar_one_or_none()
