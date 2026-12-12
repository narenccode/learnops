"""User-facing strings of the storage adapter (PRD UI-05, root CLAUDE.md section 6).

Each message says what happened and what to do next. None repeats a key, a path, a bucket name or
a service's own error text: any of them can hold a name or a secret (PRD OPS-04).

The adapter is shared by modules, so a message that is raised by a store (not by the settings) never
names a module's own variables.
"""

KEY_INVALID = (
    "A storage key must be a relative path such as 'courses/intro/01-setup/01-install/lesson.json': "
    "no leading '/', no '..', no scheme or drive, no backslash and no empty part. Build it with "
    "libs/media_paths and try again."
)
PREFIX_INVALID = (
    "A storage prefix must be empty or a relative folder path without a trailing '/'. "
    "Build it with libs/media_paths and try again."
)
NOT_FOUND = "The file is not in the media store. Check the lesson was processed, then try again."
TOO_BIG_FOR_MEMORY = (
    "That file is larger than {limit} bytes, so it is not read into memory. "
    "Use get_file to copy it to a local file instead."
)
LOCAL_FAILED = (
    "The media folder could not be read or written ({error}). "
    "Check that the media folder exists, is writable and has free space, then try again."
)
S3_FAILED = (
    "The media bucket refused or could not complete the request ({code}). "
    "Check the bucket address, the bucket name and the access key in your settings, then try again."
)

CONFIG_BAD_BACKEND = (
    "{name} is '{value}', which is not a storage backend. Set it to 'local' or 's3'."
)
CONFIG_MISSING = (
    "{name} is not set (or is still the placeholder), and {backend} storage needs it. "
    "Set {name} in your environment; see .env.example."
)
CONFIG_BAD_ENDPOINT = (
    "{name} must be an http:// or https:// address without a user name or password. "
    "Set {name} to the address of your S3-compatible service, or remove it to use Amazon S3."
)
CONFIG_BAD_PREFIX = (
    "The storage setting prefix must be capital letters, digits and single underscores, starting "
    "with a letter, such as MEDIA. Fix the prefix in the code that calls the storage settings."
)
