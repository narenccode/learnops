"""The texts of the checkpoint cue builder (PRD UI-05): what happened, then what to do. None of them
holds a chapter title or any lesson text, which can hold personal data."""

BAD_LESSON = (
    "The lesson {lesson!r} is not a lesson folder name such as 01-intro/02-variables or "
    "live-2026a/03-loops, so no activity name was made. Check the lesson's folder."
)
BAD_REVISION = "The revision must be a whole number from 1, so no activity name was made. Draft the questions again."
BAD_CHAPTER = (
    "The chapter number must be a whole number from 1 to 99, so no activity name was made. "
    "A lesson with more than 99 chapters cannot have checkpoint questions."
)
BAD_IDNUMBER = (
    "Chapter {number} has an activity idnumber that is not lowercase letters and digits "
    "separated by single hyphens, so no cue was written. Draft its questions again."
)
BAD_CHAPTER_NUMBER = (
    "A chapter number must be a whole number from 1 to 99, so no cue was written. "
    "Draft the questions again."
)
WRONG_CHAPTER = (
    "The activity idnumber of chapter {number} does not match its chapter number, so no cue "
    "was written. Draft the questions again."
)
BAD_DURATION = (
    "The length of the video must be a finite number of seconds, at least 0, so no cue was "
    "written. Process the lesson again."
)
BAD_TIME = (
    "Chapter {number} has an end time that is not a number of seconds, at least 0, so no cue "
    "was written. Process the lesson again."
)
NO_TITLE = "Chapter {number} has no title, so no cue was written. Give the chapter a title and approve it again."
TWICE = (
    "Chapter {number} or its activity idnumber appears twice among the approved chapters, so no "
    "cue was written. Draft the questions again."
)
AFTER_THE_END = (
    "Chapter {number} ends after the end of the video, so no cue was written. Process the "
    "lesson again, then draft and approve the questions again."
)
INVALID = (
    "The cues did not pass the cue file check ({detail}), so no cue was written. Draft the "
    "questions again."
)
