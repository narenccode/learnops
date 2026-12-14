"""User-facing messages for refused uploads (PRD UI-05, design section 10)."""

BAD_TYPE = "Only mp4, mov, mkv and webm videos are accepted. Choose another file."
EMPTY = "The file is empty. Choose another file."
TOO_LARGE = (
    "The file is larger than the limit of {limit}. Make it smaller and upload it again."
)
NOT_A_VIDEO = "The file's content does not match its .{extension} ending. Export it again, or choose another file."
BAD_SETTING = "{name} must be a whole number from 1 to {maximum}."
