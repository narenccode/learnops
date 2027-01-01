"""The writer for H5P.QuestionSet (B7 "question set")."""

import uuid
from typing import Any

from h5p.models import Question, QuestionSet
from h5p.package import (
    MULTI_CHOICE,
    QUESTION_SET,
    as_html,
    as_title,
    build_package,
    library_name,
)


def question_set_content(questions: list[dict[str, Any]]) -> dict[str, Any]:
    """The content of a question set around already-built questions, one shape for every kind of question."""
    return {
        "progressType": "dots",
        "passPercentage": 50,
        "disableBackwardsNavigation": False,
        "introPage": {"showIntroPage": False},
        "endGame": {
            "showResultPage": True,
            "showSolutionButton": True,
            "showRetryButton": True,
        },
        "questions": questions,
    }


def write_question_set(question_set: QuestionSet) -> bytes:
    """Return the bytes of a ``.h5p`` file. Nothing is graded here: see B7 rule R1."""
    content = question_set_content(
        [
            _multiple_choice(question_set.title, position, question)
            for position, question in enumerate(question_set.questions)
        ]
    )
    return build_package(question_set.title, [QUESTION_SET, MULTI_CHOICE], content)


def _answer(text: str, correct: bool, feedback: str) -> dict[str, Any]:
    return {
        "text": f"<div>{as_html(text)}</div>",
        "correct": correct,
        "tipsAndFeedback": {
            "tip": "",
            "chosenFeedback": f"<div>{as_html(feedback)}</div>" if feedback else "",
            "notChosenFeedback": "",
        },
    }


def _multiple_choice(title: str, position: int, question: Question) -> dict[str, Any]:
    seed = f"{title}\n{position}\n{question.text}"
    return {
        "library": library_name(MULTI_CHOICE),
        "subContentId": str(uuid.uuid5(uuid.NAMESPACE_URL, seed)),
        "metadata": {
            "contentType": "Multiple Choice",
            "license": "U",
            "title": as_title(question.text),
        },
        "params": {
            "question": f"<p>{as_html(question.text)}</p>",
            "answers": [
                _answer(question.correct, True, question.explanation.strip()),
                *(_answer(text, False, "") for text in question.distractors),
            ],
            "behaviour": {
                "enableRetry": True,
                "enableSolutionsButton": True,
                "type": "auto",
                "randomAnswers": True,
                "singlePoint": False,
                "passPercentage": 100,
            },
        },
    }
