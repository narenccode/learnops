"""The texts of the checkpoint review routes (PRD UI-05): what happened, then what to do. None of them
holds a question, a title or a spoken word, which can hold personal data."""

BAD_BODY = "The request was not understood. Reload the page and try again."
BAD_CHAPTER = (
    "The chapter must be a whole number from 1 to 99. Reload the page and try again."
)
NOT_A_MENTOR = (
    "Only a mentor or an administrator of this course can review checkpoint questions."
)
NOT_FOUND = "No such lesson. Check the address."
NOT_APPROVED = (
    "The lesson is not approved yet, so its checkpoint questions cannot be reviewed. Approve the "
    "lesson first."
)
NO_SUCH_CHAPTER = (
    "Chapter {number} has no drafted questions. Draft the questions first."
)
CHAPTER_STALE = (
    "Chapter {number} was made for an earlier version of the lesson, so it cannot be changed or "
    "approved. Draft its questions again."
)
CHAPTER_DROPPED = "Chapter {number} has no questions, so there is nothing to approve. Draft its questions again."
NOTHING_APPROVED = "No chapter is approved yet, so there is nothing to download. Approve a chapter first."
DOWNLOAD_FAILED = "The download could not be made. {detail}"
NOTHING_TO_APPROVE = (
    "No chapter has drafted questions to approve. Draft the questions first."
)
STORAGE = "The lesson's files could not be read or written. Try again, and tell an administrator if it keeps failing."
CUES_FAILED = "The cue file could not be made, so nothing was approved. {detail}"
TOO_MANY = "A chapter can have at most {most} questions. Drop some and save again."

QUESTION_REFUSED = "Question {number} cannot be used: {reason} Fix it and save again."
NOT_A_LIST = "The questions must be a list. Reload the page and try again."
NOT_AN_OBJECT = "is not in the expected form."
MISSING_FIELD = "needs a question, a correct answer, wrong answers and an explanation."
EMPTY_TEXT = "has an empty {field}."
TOO_LONG = "has a {field} longer than {most} characters."
WRONG_COUNT = "needs 2 or 3 wrong answers."
LINK = "has a web address or link, which is not allowed in a question."
SAME_ANSWERS = "has answers that repeat, so no answer can be marked correct."
NOT_READY_TO_DRAFT = "The lesson is not ready and approved, so its questions cannot be drafted. Approve the lesson first, then draft again."
QUEUE_FAILED = "The drafting could not be queued. Try again, and tell an administrator if it keeps failing."
