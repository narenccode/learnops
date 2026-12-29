"""User-facing messages of the checkpoint step (UI-05). None holds transcript or model text."""

from typing import Final

NO_SPEECH: Final = "This chapter has no speech, so no question can be drafted. Check the chapter times."
NO_USABLE_QUESTION: Final = (
    "The model gave no usable question for this chapter. Draft the chapter again."
)
BAD_QUESTION_COUNT: Final = (
    "{variable} must be a whole number from 1 to {most}. Leave it empty for {default}."
)
