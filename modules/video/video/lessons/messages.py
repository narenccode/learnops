"""User-facing messages for creating a lesson (PRD UI-05)."""

BAD_TITLE = "Give the {name} a title of 1 to 200 ordinary characters."
NO_SLUG = "The {name} title needs at least one English letter or digit, because it names the folder."
BAD_NUMBER = "The {name} number must be a whole number from 1 to 99."
LESSON_EXISTS = (
    "This course already has a lesson with that module and lesson. "
    "Choose another number or title, or open the existing lesson."
)
COURSE_NOT_LINKED = (
    "This Moodle course has no name on file yet, so its folder cannot be named. "
    "Open Video once from the course in Moodle as a teacher, then try again."
)
BAD_FORM = "The form was not complete. Fill in the module and lesson numbers and titles, then try again."
