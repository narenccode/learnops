"""Every string of the smoke test (PRD UI-05, root CLAUDE.md section 6).

Messages go to the error stream and say what happened and what to do next. The JSON `detail` texts are fixed
phrases: they never hold an address, a token, a path or the text of an error, because the harness keeps them.
"""

NO_SETTING = "{name} is not set. Set it in the environment and run the test again."
BAD_URL = (
    "{name} must be an https address such as https://tools.example:8443, or with the path a proxy serves Video under, such as https://tools.example/video (http is accepted only for localhost, "
    "127.0.0.1 or [::1]), because the session is sent with every request. Fix it and run the test again."
)
BAD_NUMBER = "{name} must be a whole number of seconds above zero. Fix it or remove it to use {default}."
BAD_FLAG = "{name} must be true or false. Fix it or remove it to use false."
NO_FILE = "{name} does not name a readable video file (mp4, mov, mkv or webm, up to 200 MB). Fix it and run the test again."
BAD_ARGUMENTS = (
    "The smoke test takes only --check and --dry-run (the text you gave is not repeated because it can hold a secret). "
    "Settings and the session come from VIDEO_SMOKE_ variables, never the command line."
)
CHECKED = "The settings are complete. No step was run and nothing was created."
PLAN = (
    "Would check /health, create a lesson, upload the test video, wait for processing, look for the lesson in the "
    "list, and remove the lesson. Nothing was created."
)

# JSON detail texts
OK = "ok"
NOT_RUN_REFUSED = "the service refused the session or the course is not set up"
NOT_RUN_SETTINGS = "settings are missing or wrong"
NOT_RUN_BEFORE = "an earlier step failed"
NOT_RUN_CHECK = "no step is run by --check or --dry-run"
NOT_RUN_SPEECH = "needs the speech service and model"
NOT_RUN_FLAG = "the slide index is switched off"
HEALTH_FAILED = "the service did not answer /health"
CREATE_FAILED = "the lesson could not be created"
UPLOAD_FAILED = "the upload did not finish"
TIMEOUT = "did not finish within the time limit"
STEP_FAILED = "the step failed"
LIST_FAILED = "the lesson is not in the status list"
REMOVED = "removed (kept in the trash for 30 days)"
REMOVE_FAILED = "the lesson could not be removed"
NOT_VERIFIED = (
    "the status list could not be read after removal, so the removal is not confirmed"
)
STILL_LISTED = "the lesson is still in the status list after removal"
