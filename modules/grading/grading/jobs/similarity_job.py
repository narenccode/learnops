"""The `similarity` job (FR-G-04; design §3.1, §5.3; §13 row 25): compare one cohort's fingerprints.

The fetch worker queues one job per assignment that gained a version, in the transaction that
stores it (`queue_similarity`; the key names the site, course, assignment, method and run). The
job then:
1. takes the cohort: the current version of each learner for that site, course and assignment
   (never a `stale` one), the guide's Q68 scope (#112, 20 Dec 2026). One learner's versions are
   never compared with each other;
2. refuses a cohort above `GRADING_SIMILARITY_MAX_COHORT` (200 by default, Q49) with
   `cohort_too_large`: pairwise comparison is quadratic, and a mentor sees "not checked";
3. for each kind (report, and code once the sandbox stores code fingerprints), reads the `ok`
   fingerprints of the current method only, so fingerprints of two methods are never compared,
   and scores every pair: the larger of the two containment ratios (§3.1 "Pair score");
4. stores a flag for each pair at or above that kind's threshold, the smaller version id first,
   in one transaction with the lease checked and the job's row locked. A pair already flagged
   keeps its row, and so the mentor's acknowledgement.

A version with no fingerprint, or a `not_checked` one, is left out and the review view shows "not
checked", never "no similarity". Flags are indicators for a mentor, never a finding (PRD §C3.11).
Nothing is logged but counts; no learner text is read, only hashes.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Any, Final

from ..similarity.code_fingerprint import code_method_version
from ..similarity.fingerprint import Fingerprint, FingerprintError, containment
from ..similarity.settings import SimilaritySettings
from .queue import Database, Job, JobQueue, JobRequest, QueueSettings, still_held
from .runner import Failed, Handler, JobContext

# Proposed: 200 versions give 19,900 pairs of set intersections, well under a minute.
SIMILARITY_MAX_RUN_S: Final = 300.0
KINDS: Final = ("report", "code")


def kind_method(kind: str, method_version: str, code_version: str) -> str:
    """The method version a kind's fingerprints are stored under: code ones name their tokenizer too."""
    return code_version if kind == "code" else method_version


def queue_similarity(
    database: Database,
    settings: QueueSettings,
    run_id: uuid.UUID,
    site_id: str,
    course_id: int,
    idnumber: str,
    method_version: str,
) -> None:
    """Queue the cohort's comparison once per run (design §5.3 key); inside the caller's
    transaction, so it commits with the versions it is about."""
    JobQueue(database, settings).enqueue(
        JobRequest(
            run_id=run_id,
            type="similarity",
            site_id=site_id,
            moodle_course_id=course_id,
            idempotency_key=(
                f"similarity:{site_id}:{course_id}:{idnumber}:{method_version}:{run_id}"
            ),
            payload={"assignment": idnumber},
        )
    )


@dataclass(frozen=True)
class Pair:
    version_a: uuid.UUID  # the smaller id, as the table's ordering check requires
    version_b: uuid.UUID
    kind: str
    score: float
    threshold: float


@dataclass(frozen=True)
class Outcome:
    cohort: int
    compared: Mapping[str, int]  # kind -> versions with a usable fingerprint
    flagged: int  # pairs at or above the threshold
    stored: int  # of those, the ones not flagged before
    status: str = "compared"


def flag_pairs(
    fingerprints: Mapping[uuid.UUID, Fingerprint], kind: str, threshold: float
) -> list[Pair]:
    """Every pair whose score reaches `threshold`, each once, the smaller id first."""
    pairs = []
    for a, b in combinations(sorted(fingerprints), 2):
        score = containment(fingerprints[a], fingerprints[b])
        if score >= threshold:
            pairs.append(Pair(a, b, kind, score, threshold))
    return pairs


def cohort(
    database: Database, site_id: str, course_id: int, idnumber: str
) -> list[uuid.UUID]:
    """The current version of each learner: the newest one that is not `stale`."""
    rows = database.execute(
        "SELECT DISTINCT ON (learner_ref) id FROM grading.submission_version "
        "WHERE site_id = %s AND moodle_course_id = %s AND assignment_idnumber = %s "
        "AND state <> 'stale' ORDER BY learner_ref, created_at DESC, id",
        (site_id, course_id, idnumber),
    ).fetchall()
    return [row[0] for row in rows]


def _fingerprints(
    database: Database, versions: Sequence[uuid.UUID], kind: str, method_version: str
) -> dict[uuid.UUID, Fingerprint]:
    rows = database.execute(
        "SELECT version_id, fingerprint FROM grading.similarity_fingerprint "
        "WHERE version_id = ANY(%s) AND kind = %s AND method_version = %s AND status = 'ok'",
        (list(versions), kind, method_version),
    ).fetchall()
    found = {}
    for version_id, value in rows:
        try:
            found[version_id] = Fingerprint.from_json(value)
        except FingerprintError:
            continue  # a damaged row is "not checked", never a score
    return found


def compare_cohort(
    database: Database,
    site_id: str,
    course_id: int,
    idnumber: str,
    settings: SimilaritySettings,
    held: Callable[[], bool] = lambda: True,
) -> Outcome:
    """Score and store flags under the same assignment fence used by fetch version updates."""
    stored = 0
    with database.transaction():
        # Fetch uses this lock while inserting a resubmission and marking prior versions stale.
        # Holding it through flag persistence makes the cohort and fingerprints current together.
        database.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"grading.versions:{site_id}:{course_id}:{idnumber}",),
        )
        versions = cohort(database, site_id, course_id, idnumber)
        if len(versions) > settings.max_cohort:
            raise Failed("cohort_too_large")
        method = settings.method.version
        code_version = code_method_version(settings.method)
        compared: dict[str, int] = {}
        pairs: list[Pair] = []
        for kind in KINDS:
            used = kind_method(kind, method, code_version)
            prints = _fingerprints(database, versions, kind, used)
            compared[kind] = len(prints)
            pairs += flag_pairs(prints, kind, settings.threshold(kind))
        if not held():
            return Outcome(len(versions), compared, len(pairs), 0, "lease_lost")
        for pair in pairs:
            inserted = database.execute(
                "INSERT INTO grading.similarity_flag (version_a, version_b, score, threshold, "
                "kind, method_version) VALUES (%s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (version_a, version_b, kind, method_version) DO NOTHING "
                "RETURNING id",
                (
                    pair.version_a,
                    pair.version_b,
                    pair.score,
                    pair.threshold,
                    pair.kind,
                    kind_method(pair.kind, method, code_version),
                ),
            ).fetchone()
            stored += inserted is not None
    return Outcome(len(versions), compared, len(pairs), stored)


def similarity_handler(
    connect: Callable[[], Any], settings: SimilaritySettings
) -> Handler:
    """The runner's handler for `similarity` jobs: its own database connection per job."""

    def handle(context: JobContext) -> None:
        job: Job = context.job
        idnumber = job.payload.get("assignment")
        if not isinstance(idnumber, str) or not idnumber:
            raise Failed("bad_payload")
        database = connect()

        def held() -> bool:
            if context.lease_lost.is_set():
                return False
            return still_held(database, job, lock=True)

        try:
            compare_cohort(
                database, job.site_id, job.moodle_course_id, idnumber, settings, held
            )
        finally:
            close = getattr(database, "close", None)
            if close is not None:
                close()

    return handle
