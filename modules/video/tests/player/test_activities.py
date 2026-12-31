"""FR-X-12 (part): what a cue shows. Made-up questions and addresses."""

import json
from typing import Any

from gateway_session import Principal
from video.pages import content_security_policy
from video.player.core import activity_hosts, build_player

from test_player_routes import LESSON_ID, Repository, client

QUESTIONS = [
    {
        "question": "What repeats?",
        "correct_answer": "A loop",
        "distractors": ["A name"],
        "explanation": "",
    }
]


class Quizzes(Repository):
    def questions(
        self, who: Principal, lesson_id: str, ref: str
    ) -> list[dict[str, Any]] | None:
        return QUESTIONS if ref == "check-01" else None


def ask(api: Any, ref: str, lesson: str = LESSON_ID) -> Any:
    return api.get(f"/lessons/{lesson}/activities/{ref}")


def test_approved_checkpoint_questions_are_served(make_lesson: Any) -> None:
    answer = ask(client(make_lesson(), Quizzes()), "check-01")
    assert answer.json() == {"kind": "quiz", "questions": QUESTIONS}
    assert answer.headers["cache-control"] == "no-store"


def test_another_activity_links_to_the_course_in_moodle(make_lesson: Any) -> None:
    answer = ask(client(make_lesson(), Quizzes()), "other-activity")
    assert answer.json() == {
        "kind": "moodle",
        "url": "https://moodle.invalid/course/view.php?id=42",
    }


def test_activities_are_refused_like_the_lesson(make_lesson: Any) -> None:
    api = client(make_lesson(), Quizzes(), cookie=False)
    assert ask(api, "check-01").status_code == 401
    assert ask(client(make_lesson(), Quizzes()), "check-01", "nope").status_code == 404
    assert ask(client(make_lesson(), Quizzes()), "Bad_Ref").status_code == 404


def test_only_allowed_https_hosts_get_a_url_cue_address(make_lesson: Any) -> None:
    refs = [
        "https://labs.example.org/try",
        "https://other.example.org/x",
        "https://labs.example.org.other.example.org/x",
        "https://labs.example.org:8443/x",
    ]
    cues = [{"t": i, "type": "url", "ref": r, "label": "L"} for i, r in enumerate(refs)]
    store = make_lesson(files={"cues.json": json.dumps(cues)})
    player = build_player(
        store,
        "courses/intro/01-basics/01-welcome",
        sign=lambda p: p,
        approved=True,
        hosts=activity_hosts({"PLAYER_ACTIVITY_HOSTS": "labs.example.org"}),
    )
    assert [c.url for c in player.cues] == [refs[0], None, None, None]


def test_the_pages_may_frame_only_the_allowed_hosts() -> None:
    assert "frame-src" not in content_security_policy({})
    policy = content_security_policy(
        {"FEATURE_PLAYER": "true", "PLAYER_ACTIVITY_HOSTS": "labs.example.org bad/host"}
    )
    assert "frame-src https://labs.example.org;" in policy
    off = content_security_policy({"PLAYER_ACTIVITY_HOSTS": "labs.example.org"})
    assert "frame-src" not in off
