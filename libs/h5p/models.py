"""Plain input models. All text is plain text; the writers escape it."""

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Question(BaseModel):
    """A single-choice question with exactly one correct answer."""

    model_config = ConfigDict(frozen=True)

    text: Text
    correct: Text
    distractors: Annotated[tuple[Text, ...], Field(min_length=1)]
    explanation: str = ""

    @model_validator(mode="after")
    def _answers_differ(self) -> Self:
        answers = [self.correct, *self.distractors]
        if len(set(answers)) != len(answers):
            raise ValueError(
                "Answers must all differ. Change or remove the repeated answer."
            )
        return self


class QuestionSet(BaseModel):
    """The questions of one practice item, in the order shown."""

    model_config = ConfigDict(frozen=True)

    title: Text
    questions: Annotated[tuple[Question, ...], Field(min_length=1)]
