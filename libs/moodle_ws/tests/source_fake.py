"""A fake Moodle that behaves as the Moodle 4.5 and 5.3 SOURCE says, for the grade-write tests.

NOT a recording and NOT lab-verified. Every behaviour here is what B4 records from reading the
code (contracts/moodle-ws.v1.md §6a, §7) or what the guide read in it (§3a, PR #64):

* get_submission_status: `lastattempt.gradingstatus` is the workflow state; `lastattempt` is left
  out when the learner lacks viewownsubmissionsummary (R6, lab check 12). The latest attempt is in
  `lastattempt.submission.attemptnumber`, or `teamsubmission` for a team assignment (5.3 lab, 7 Dec).
* get_grades: `assignments[].grades[]` with `userid`, `attemptnumber` and `grade` as text with five
  decimals (R1, R9; the decimals are lab check 13); "no grades" is a warning. Only the row of the
  learner's LATEST attempt is returned (`s.latest = 1`, B4 §6a): a grade on an earlier attempt is
  not in the answer.
* save_grade on 5.3: a submission already in readyforrelease or released keeps its old grade and
  state while the call looks successful. On 4.5 it is overwritten (R3, lab check 16).
* get_grades before the write (R16): the same answer; a learner with no grade has no row, a grade
  cleared in Moodle's screen is an empty string, a state with no grade is `-1.00000` (lab, 26 Nov).
* the three reads behind a write context (R17, R18), in the shape seen on the 5.3 lab on 7 Dec:
  the course's `groupmode`, the assignment module's `groupmode` in the course contents, and the
  feedback-comments `enabled` config of the assignment.
* save_grade on both: a grade below 0 or above the maximum is silently ignored (R9, lab check 15).

When the lab checks are run, this file must be replaced by recorded answers (design Q53).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Final

from moodle_ws import SiteSettings
from moodle_ws.errors import MoodleError

ASSIGNMENT: Final = 7
LEARNER: Final = 42
COURSE: Final = 6
LOCKED: Final = ("readyforrelease", "released")


@dataclass
class SourceFakeMoodle:
    version: str
    state: str = "notmarked"
    grade: str | None = None
    attempt: int = 0  # the attempt the stored grade belongs to
    # The learner's latest attempt; None means the attempt of the stored grade.
    latest_attempt: int | None = None
    team: bool = False  # a team assignment: the attempt is in `teamsubmission`
    max_grade: Decimal = Decimal(100)
    show_lastattempt: bool = True
    # Other learners' grade rows in the get_grades answer.
    other_rows: list[dict[str, Any]] = field(default_factory=list)
    # Returned by every get_submission_status call instead of the modelled answer.
    status_answer: Any = None
    # Returned by the first get_grades call instead of the modelled answer (R16 tests).
    first_grades_answer: Any = None
    # The three reads behind a write context (R17, R18); None leaves the field out.
    course_groupmode: Any = 0
    module_groupmode: Any = 0
    comments_enabled: Any = "1"
    # Function name -> error raised instead of answering.
    failures: dict[str, MoodleError] = field(default_factory=dict)
    # The write is applied, then this error is raised: the answer was lost (R11).
    lose_save_answer: MoodleError | None = None
    # Runs after the first status read: another person acts between the check and the write.
    between_check_and_write: Callable[[SourceFakeMoodle], None] | None = None
    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def call(
        self, settings: SiteSettings, function: str, params: Mapping[str, Any]
    ) -> Any:
        assert settings.moodle_version == self.version
        self.calls.append((function, dict(params)))
        if function in self.failures:
            raise self.failures[function]
        handler = {
            "mod_assign_get_submission_status": self._status,
            "mod_assign_get_grades": self._grades,
            "mod_assign_save_grade": self._save,
            "core_course_get_courses_by_field": self._course,
            "core_course_get_contents": self._contents,
            "mod_assign_get_assignments": self._assignments,
        }[function]
        return handler(params)

    def count(self, function: str) -> int:
        return sum(1 for name, _ in self.calls if name == function)

    def _status(self, params: Mapping[str, Any]) -> Any:
        hook = self.between_check_and_write
        if hook is not None and self.count("mod_assign_get_submission_status") == 1:
            self.between_check_and_write = None
            answer = self._status_answer()
            hook(self)
            return answer
        return self._status_answer()

    @property
    def latest(self) -> int:
        return self.attempt if self.latest_attempt is None else self.latest_attempt

    def _status_answer(self) -> Any:
        if self.status_answer is not None:
            return self.status_answer
        if not self.show_lastattempt:
            return {}
        part = "teamsubmission" if self.team else "submission"
        return {
            "lastattempt": {
                "gradingstatus": self.state,
                part: {"attemptnumber": self.latest, "status": "submitted"},
            }
        }

    def _course(self, params: Mapping[str, Any]) -> Any:
        row: dict[str, Any] = {"id": COURSE, "shortname": "DEMO", "fullname": "Demo"}
        if self.course_groupmode is not None:
            row |= {"groupmode": self.course_groupmode, "groupmodeforce": 0}
        return {"courses": [row], "warnings": []}

    def _contents(self, params: Mapping[str, Any]) -> Any:
        module: dict[str, Any] = {"id": 84, "instance": ASSIGNMENT, "modname": "assign"}
        if self.module_groupmode is not None:
            module["groupmode"] = self.module_groupmode
        other = {"id": 85, "instance": 99, "modname": "assign", "groupmode": 1}
        return [{"id": 1, "section": 0, "modules": [other, module]}]

    def _assignments(self, params: Mapping[str, Any]) -> Any:
        configs = [
            {
                "plugin": "comments",
                "subtype": "assignfeedback",
                "name": "commentinline",
                "value": "0",
            }
        ]
        if self.comments_enabled is not None:
            configs.append(
                {
                    "plugin": "comments",
                    "subtype": "assignfeedback",
                    "name": "enabled",
                    "value": self.comments_enabled,
                }
            )
        assignment = {
            "id": ASSIGNMENT,
            "cmid": 84,
            "course": COURSE,
            "configs": configs,
        }
        return {
            "courses": [{"id": COURSE, "assignments": [assignment]}],
            "warnings": [],
        }

    def _grades(self, params: Mapping[str, Any]) -> Any:
        if self.first_grades_answer is not None:
            answer, self.first_grades_answer = self.first_grades_answer, None
            return answer
        own_row = self.grade is not None and self.attempt == self.latest
        if not own_row and not self.other_rows:
            return {
                "assignments": [],
                "warnings": [
                    {"item": "assignment", "itemid": ASSIGNMENT, "warningcode": "3"}
                ],
            }
        rows = list(self.other_rows)
        if own_row:
            rows.append(
                {"userid": LEARNER, "attemptnumber": self.attempt, "grade": self.grade}
            )
        return {
            "assignments": [{"assignmentid": ASSIGNMENT, "grades": rows}],
            "warnings": [],
        }

    def _save(self, params: Mapping[str, Any]) -> Any:
        self._apply(params)
        if self.lose_save_answer is not None:
            raise self.lose_save_answer
        return None

    def _apply(self, params: Mapping[str, Any]) -> None:
        if self.version == "5.3" and self.state in LOCKED:
            return  # the call looks successful; nothing changes
        grade = Decimal(str(params["grade"]))
        if not Decimal(0) <= grade <= self.max_grade:
            # Silently ignored, no error. Whether the state still changes is not known; the
            # grade-value read-back fails either way.
            return
        self.grade = f"{grade:.5f}"
        self.attempt = params["attemptnumber"]
        self.state = params["workflowstate"]
