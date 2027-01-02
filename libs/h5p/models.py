"""Plain input models. All text is plain text; the writers escape it."""

from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from h5p.package import as_title

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _has_a_title(text: str) -> str:
    if not as_title(text):
        raise ValueError("Nothing is left without < and >. Add some words.")
    return text


# The longest text the model task can return (modules/studio practice tasks); the layout of a drag-and-drop
# exercise depends on it.
ItemText = Annotated[Text, StringConstraints(max_length=120)]
StepText = Annotated[Text, StringConstraints(max_length=160)]
InstructionText = Annotated[Text, StringConstraints(max_length=300)]

# Text that is also used as a title, where the angle brackets are removed.
TitleText = Annotated[Text, AfterValidator(_has_a_title)]


class Question(BaseModel):
    """A single-choice question with exactly one correct answer."""

    model_config = ConfigDict(frozen=True)

    text: TitleText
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

    title: TitleText
    questions: Annotated[tuple[Question, ...], Field(min_length=1)]


class Pair(BaseModel):
    """One item and the target it belongs on."""

    model_config = ConfigDict(frozen=True)

    item: ItemText
    target: ItemText


class Matching(BaseModel):
    """Drag each item onto its target: two to eight pairs, no item or target twice."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["matching"] = "matching"
    instruction: InstructionText
    pairs: Annotated[tuple[Pair, ...], Field(min_length=2, max_length=8)]

    @model_validator(mode="after")
    def _all_differ(self) -> Self:
        for side in ([p.item for p in self.pairs], [p.target for p in self.pairs]):
            if len(set(side)) != len(side):
                raise ValueError(
                    "Items must all differ and targets must all differ. "
                    "Change or remove the repeated one."
                )
        return self


class Ordering(BaseModel):
    """Drag the steps into their order: three to eight steps, none twice."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["ordering"] = "ordering"
    instruction: InstructionText
    steps: Annotated[tuple[StepText, ...], Field(min_length=3, max_length=8)]

    @model_validator(mode="after")
    def _steps_differ(self) -> Self:
        if len(set(self.steps)) != len(self.steps):
            raise ValueError(
                "Steps must all differ. Change or remove the repeated step."
            )
        return self


class DragAndDropSet(BaseModel):
    """The exercises of one practice item, in the order shown."""

    model_config = ConfigDict(frozen=True)

    title: TitleText
    exercises: Annotated[
        tuple[Matching | Ordering, ...], Field(min_length=1, max_length=10)
    ]
