"""Words the review routes answer with (PRD UI-05). The other messages come from the modules they call."""

BAD_BODY = (
    'Send the chapter titles as JSON: {"titles": ["first title", "second title"]}.'
)
ADMIN_ONLY = "Only an administrator can process a lesson again. Ask your administrator."
BAD_ACTION = "That did not work. Reload the page and try again; tell your administrator if it happens again."
QUEUED = (
    "The lesson is queued to be processed again. The new version waits for approval."
)
