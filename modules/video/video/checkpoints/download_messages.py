"""The texts of the checkpoint download builder (PRD UI-05): what happened, then what to do. None of
them holds a chapter title or a question, which can hold personal data."""

NOTHING_APPROVED = (
    "No chapter is approved yet, so there is nothing to download. Approve at least one chapter "
    "of questions, then download again."
)
TWICE = (
    "Chapter {number} or its activity idnumber appears twice among the approved chapters, so "
    "nothing was built. Draft the questions again."
)
BAD_IDNUMBER = (
    "Chapter {number} has an activity idnumber that is not lowercase letters and digits "
    "separated by single hyphens, so nothing was built. Draft its questions again."
)
BAD_CHAPTER_NUMBER = (
    "A chapter number must be a whole number from 1 to 99, so nothing was built. "
    "Draft the questions again."
)
WRONG_CHAPTER = (
    "The activity idnumber of chapter {number} does not match its chapter number, so nothing "
    "was built. Draft the questions again."
)
NO_TITLE = (
    "Chapter {number} has no title that can be used (nothing is left without < and >), so "
    "nothing was built. Give the chapter a title and approve it again."
)
NO_QUESTIONS = (
    "Chapter {number} has no questions, so nothing was built. Draft its questions again or "
    "drop the chapter."
)
BAD_QUESTIONS = (
    "The questions of chapter {number} cannot be written as an H5P file, so nothing was built. "
    "Check that each question has one correct answer and different answers, then approve again."
)

FRAGMENT_HEADER = (
    "# Add these activities to the course package's course.yaml (or add each .h5p file to the course by hand).\n"
    "# Put them in the section that holds the lesson, directly after the Page that embeds the video,\n"
    "# in this order (chapter order), with nothing between them.\n"
    "# Unpack this zip into the package folder so that each `file` path below is found.\n"
    "# Every activity is ungraded. If you add one by hand in Moodle, set its grade type to None.\n"
)
