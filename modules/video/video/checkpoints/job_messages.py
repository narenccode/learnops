"""The texts of the checkpoint drafting job (PRD UI-05). None holds a chapter title, a spoken word or a
question; they are stored in `video.job.error_message` and shown on the lesson page."""

NOT_ELIGIBLE = "The lesson is not ready and approved any more, so no question was drafted. Approve the lesson, then draft again."
CHAPTERS_FAILED = "Chapters {numbers} were not drafted. Draft them again."
STOPPED = "The checkpoint step stopped on an unexpected {kind}. Draft again."
LOST = "The worker stopped while this job was running. Draft again."
