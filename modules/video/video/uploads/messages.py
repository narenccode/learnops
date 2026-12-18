"""User-facing messages for refused uploads (PRD UI-05, design section 10)."""

BAD_TYPE = "Only mp4, mov, mkv and webm videos are accepted. Choose another file."
TRACK_NOT_MP4 = (
    "Camera and screen videos must be mp4 files, because they are listed with the lesson without being converted. "
    "Export the video as mp4 and choose it again."
)
EMPTY = "The file is empty. Choose another file."
TOO_LARGE = (
    "The file is larger than the limit of {limit}. Make it smaller and upload it again."
)
NOT_A_VIDEO = "The file's content does not match its .{extension} ending. Export it again, or choose another file."
BAD_SETTING = "{name} must be a whole number from 1 to {maximum}."
NO_LESSON = (
    "That lesson is not in this course. Go back to the lesson list and start again."
)
ALREADY_UPLOADED = "This lesson already has a video of that kind. Open the lesson list, or start a new lesson."
BAD_FORM = (
    "The upload form was not complete. Reload the page and choose the file again."
)
NOT_FOUND = "That upload is not found. Start the upload again."
NOT_FROM_THE_PAGE = "The request did not come from the Video page, so nothing was changed. Reload the page."
SESSION_ENDED = "Your session has ended. Open the tool again from your Moodle course, then resume the upload."
