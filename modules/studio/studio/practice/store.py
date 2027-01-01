"""The practice drafts in the database (FR-S-12, slice 3; design 15.4).

One draft is one set of items of one kind for one week. It is queued, drafted by the model, then
reviewed item by item; the card of items lives in the row (card.py). The worker's queue step (queue.py)
and the routes (practice_web.py) use it; the audit entries (OPS-06) are written by the caller in the same
transaction (db.py), and the accounts' rights are in the README.

Every function takes an open psycopg connection in autocommit mode. A step works only from the state
before it, and a refusal says which state it needs. Nothing here logs, and no message repeats model text.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from studio import messages
from studio.package_store import Author
from studio.practice import card
from studio.practice.tasks import (
    MAX_ITEMS,
    MIN_NODES,
    TASKS,
    PracticeConflict,
    PracticeError,
    PracticeNotFound,
)

REVIEWABLE = (
    "ready",
    "kept",
    "dropped",
)  # the states in which a mentor may keep or drop items
MAX_DAYS = 365

_COLUMNS = (
    "id, package_id, package_version_id, week_slug, kind, max_items, card, state, "
    "prompt_version, provider, model, requested_by_iss, requested_by_sub, "
    "reviewed_by_iss, reviewed_by_sub, created_at, reviewed_at, failure"
)


@dataclass(frozen=True)
class Draft:
    id: UUID
    package_id: UUID
    package_version_id: UUID
    week_slug: str
    kind: str
    max_items: int
    card: list[dict[str, Any]]
    state: str
    prompt_version: str | None
    provider: str | None
    model: str | None
    requested_by: Author
    reviewed_by: Author | None
    created_at: datetime
    reviewed_at: datetime | None
    # What a failed draft says to the mentor (what happened, what to do); None for any other state.
    failure: str | None = None


def _draft(row: tuple[Any, ...]) -> Draft:
    reviewer = Author(iss=row[13], sub=row[14]) if row[13] is not None else None
    return Draft(
        id=row[0],
        package_id=row[1],
        package_version_id=row[2],
        week_slug=row[3],
        kind=row[4],
        max_items=row[5],
        card=row[6],
        state=row[7],
        prompt_version=row[8],
        provider=row[9],
        model=row[10],
        requested_by=Author(iss=row[11], sub=row[12]),
        reviewed_by=reviewer,
        created_at=row[15],
        reviewed_at=row[16],
        failure=row[17],
    )


def create_draft(
    connection: psycopg.Connection[Any],
    *,
    package_id: UUID,
    package_version_id: UUID,
    week_slug: str,
    kind: str,
    max_items: int,
    requested_by: Author,
) -> UUID:
    """Queue a draft. The kind and the number are checked here, in words, before the table's own checks."""
    if kind not in TASKS:
        raise PracticeError(
            messages.PRACTICE_UNKNOWN_KIND.format(kind=kind, kinds=", ".join(TASKS))
        )
    low = MIN_NODES if kind == "branching" else 1
    if not low <= max_items <= MAX_ITEMS:
        raise PracticeError(
            messages.PRACTICE_BAD_ITEM_COUNT.format(
                low=low, high=MAX_ITEMS, value=max_items
            )
        )
    row = connection.execute(
        "INSERT INTO studio.practice_draft (package_id, package_version_id, week_slug, kind, max_items, "
        "requested_by_iss, requested_by_sub) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (
            package_id,
            package_version_id,
            week_slug,
            kind,
            max_items,
            requested_by.iss,
            requested_by.sub,
        ),
    ).fetchone()
    assert row is not None
    found: UUID = row[0]
    return found


def get_draft(connection: psycopg.Connection[Any], draft_id: UUID) -> Draft | None:
    row = connection.execute(
        f"SELECT {_COLUMNS} FROM studio.practice_draft WHERE id = %s",  # noqa: S608 - fixed names
        (draft_id,),
    ).fetchone()
    return None if row is None else _draft(row)


def list_drafts(connection: psycopg.Connection[Any], package_id: UUID) -> list[Draft]:
    """The drafts of one package, oldest first."""
    rows = connection.execute(
        f"SELECT {_COLUMNS} FROM studio.practice_draft WHERE package_id = %s "  # noqa: S608 - fixed names
        "ORDER BY created_at, id",
        (package_id,),
    ).fetchall()
    return [_draft(row) for row in rows]


def _wrong_state(
    connection: psycopg.Connection[Any], draft_id: UUID, needed: tuple[str, ...]
) -> PracticeError:
    """The refusal for a draft that is not in a state a step needs: missing, or in another state."""
    row = connection.execute(
        "SELECT state FROM studio.practice_draft WHERE id = %s", (draft_id,)
    ).fetchone()
    if row is None:
        return PracticeNotFound(messages.PRACTICE_NO_DRAFT)
    return PracticeConflict(
        messages.PRACTICE_DRAFT_STATE.format(state=row[0], needed=" or ".join(needed))
    )


class ClaimLost(Exception):
    """The worker no longer holds the draft: its lease ran out and the draft was taken again, so what it
    would record belongs to nobody. The caller drops its work and writes nothing."""


# The worker's name and the take (`attempts`) it was given: the name alone is not enough, because a worker
# whose lease ran out can take the same draft again and its old take must not write.
Claim = tuple[str, int]


def begin_drafting(connection: psycopg.Connection[Any], draft_id: UUID) -> None:
    """The worker takes a queued draft."""
    row = connection.execute(
        "UPDATE studio.practice_draft SET state = 'drafting' "
        "WHERE id = %s AND state = 'queued' RETURNING id",
        (draft_id,),
    ).fetchone()
    if row is None:
        raise _wrong_state(connection, draft_id, ("queued",))


def fail_draft(
    connection: psycopg.Connection[Any],
    draft_id: UUID,
    reason: str | None = None,
    *,
    claim: Claim | None = None,
) -> None:
    """The model could not make a usable answer. A failed draft is final; it is deleted after a while.

    `reason` is the sentence the mentor reads: what happened and what to do, never model text. The claim
    on the draft is let go. With `claim` (the worker's name and take) only the worker that still holds the
    draft can fail it; another raises `ClaimLost` and changes nothing."""
    if claim is not None:
        held = connection.execute(
            "UPDATE studio.practice_draft SET state = 'failed', failure = %s, "
            "claimed_by = NULL, lease_expires_at = NULL "
            "WHERE id = %s AND state = 'drafting' AND claimed_by = %s AND attempts = %s "
            "RETURNING id",
            (reason, draft_id, claim[0], claim[1]),
        ).fetchone()
        if held is None:
            raise ClaimLost
        return
    row = connection.execute(
        "UPDATE studio.practice_draft SET state = 'failed', failure = %s, "
        "claimed_by = NULL, lease_expires_at = NULL "
        "WHERE id = %s AND state IN ('queued', 'drafting') RETURNING id",
        (reason, draft_id),
    ).fetchone()
    if row is None:
        raise _wrong_state(connection, draft_id, ("queued", "drafting"))


def save_answer(
    connection: psycopg.Connection[Any],
    draft_id: UUID,
    output: dict[str, Any],
    *,
    prompt_version: str,
    provider: str,
    model: str,
    claim: Claim | None = None,
) -> list[dict[str, Any]]:
    """Turn the model's answer into the card and mark the draft ready for review.

    With `claim` (the worker's name and take) only the worker that still holds the draft can save: another
    raises `ClaimLost` and nothing is written.

    The answer is checked against the draft's own kind and `max_items`; one that does not fit is refused
    and the draft stays `drafting`. Returns the card.

    The prompt, provider and model are the record of where the set came from, so one that says nothing is
    refused here, in words, before the table's own check."""
    for field, value in (
        ("prompt_version", prompt_version),
        ("provider", provider),
        ("model", model),
    ):
        if not value.strip():
            raise PracticeError(messages.PRACTICE_BAD_SOURCE.format(field=field))
    with connection.transaction():
        row = connection.execute(
            "SELECT kind, max_items, state, claimed_by, attempts "
            "FROM studio.practice_draft WHERE id = %s FOR UPDATE",
            (draft_id,),
        ).fetchone()
        if claim is not None and row is not None and (row[3], row[4]) != claim:
            raise ClaimLost
        if row is None or row[2] != "drafting":
            raise _wrong_state(connection, draft_id, ("drafting",))
        items = card.card_from_output(row[0], output, row[1])
        connection.execute(
            "UPDATE studio.practice_draft SET card = %s, state = 'ready', "
            "prompt_version = %s, provider = %s, model = %s, "
            "claimed_by = NULL, lease_expires_at = NULL WHERE id = %s",
            (Jsonb(items), prompt_version, provider, model, draft_id),
        )
    return items


def _save_review(
    connection: psycopg.Connection[Any],
    draft_id: UUID,
    items: list[dict[str, Any]],
    reviewer: Author,
) -> Draft:
    """Write a reviewed card: the set's own state follows from its items, and the reviewer and the time are
    recorded. The caller holds the row's lock."""
    connection.execute(
        "UPDATE studio.practice_draft SET card = %s, state = %s, "
        "reviewed_by_iss = %s, reviewed_by_sub = %s, reviewed_at = now() WHERE id = %s",
        (Jsonb(items), card.set_state(items), reviewer.iss, reviewer.sub, draft_id),
    )
    found = get_draft(connection, draft_id)
    assert found is not None
    return found


def mark_item(
    connection: psycopg.Connection[Any],
    draft_id: UUID,
    item_id: str,
    state: str,
    reviewer: Author,
) -> Draft:
    """A mentor keeps or drops one item (or puts it back to pending). The set's own state follows from
    its items, and the reviewer and the time are recorded. The row is locked while it is read and
    written, so two choices at once cannot overwrite each other."""
    with connection.transaction():
        row = connection.execute(
            "SELECT card, state FROM studio.practice_draft WHERE id = %s FOR UPDATE",
            (draft_id,),
        ).fetchone()
        if row is None or row[1] not in REVIEWABLE:
            raise _wrong_state(connection, draft_id, REVIEWABLE)
        return _save_review(
            connection, draft_id, card.mark(row[0], item_id, state), reviewer
        )


def edit_item(
    connection: psycopg.Connection[Any],
    draft_id: UUID,
    item_id: str,
    content: Any,
    reviewer: Author,
) -> Draft:
    """A mentor replaces one item with her own version, which puts it back to pending.

    The new content is checked as a model answer is (`card.edit`), against the draft's own kind and
    `max_items`; one that does not fit is refused and nothing changes. The row is locked as in `mark_item`."""
    with connection.transaction():
        row = connection.execute(
            "SELECT card, state, kind, max_items FROM studio.practice_draft "
            "WHERE id = %s FOR UPDATE",
            (draft_id,),
        ).fetchone()
        if row is None or row[1] not in REVIEWABLE:
            raise _wrong_state(connection, draft_id, REVIEWABLE)
        items = card.edit(row[2], row[0], item_id, content, row[3])
        return _save_review(connection, draft_id, items, reviewer)


def purge_expired(connection: psycopg.Connection[Any], days: int) -> int:
    """Delete dropped and failed drafts older than `days` (design 15.4); how many were deleted.

    A draft's age is counted from its review when it has one, otherwise from when it was made. Ready,
    kept and approved drafts are never deleted here."""
    if not 1 <= days <= MAX_DAYS:
        raise PracticeError(messages.PRACTICE_BAD_DAYS.format(value=days))
    cursor = connection.execute(
        "DELETE FROM studio.practice_draft WHERE state IN ('dropped', 'failed') "
        "AND COALESCE(reviewed_at, created_at) < now() - make_interval(days => %s)",
        (days,),
    )
    return cursor.rowcount


__all__ = [
    "Draft",
    "begin_drafting",
    "create_draft",
    "edit_item",
    "fail_draft",
    "get_draft",
    "list_drafts",
    "mark_item",
    "purge_expired",
    "save_answer",
]
