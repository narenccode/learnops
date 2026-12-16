"""Every string of the tracks step (PRD UI-05, root CLAUDE.md section 6): what happened and what to do next.

No message holds a path, an address or the text of an error: the status page shows these words to a mentor."""

BAD_OPTIONS = (
    "The options were not understood (the text you typed is not repeated because it can hold a secret). "
    "Use: python -m video.tracks FOLDER [--camera FILE] [--screen FILE] [--dry-run | --check] [--config FILE]."
)
NO_FOLDER = (
    "Give the lesson folder, for example .../courses/<course>/<module>/<lesson>."
)
BAD_FOLDER = "The lesson folder must end in courses/<course>/<module>/<lesson>. Check the folder and run the command again."
NO_TRACKS = "No camera or screen file was given, so there is nothing to do. Give --camera FILE, --screen FILE or both."
BOTH_MODES = "Use --dry-run or --check, not both."
CONFIG_FAILED = (
    "The --config file could not be read. It may hold only camera, screen (file names), dry-run and check "
    "(true or false), each once."
)
NOT_FOUND = "The {role} video was not found. Upload it again from the upload form."
NOT_A_FILE = "The {role} video is not an ordinary file, so it was not used. Upload it again from the upload form."
EMPTY = "The {role} video is empty. Upload it again from the upload form."
TOO_LARGE = "The {role} video is larger than {limit}. Upload a smaller file."
NOT_MP4 = (
    "The {role} video is not an mp4 file. Camera and screen videos must be mp4 (H.264 is best): export "
    "it as mp4 and upload it again."
)
SAVE_FAILED = "The {role} video could not be saved in the lesson folder. Check the free space, then retry the lesson."
UNEXPECTED = "The camera and screen check stopped on an unexpected {error}. Retry; if it repeats, report the step name."
CHECK_OK = "The {roles} video is ready to be put in the lesson folder."
DRY_RUN = "Would check the {roles} video and copy it into the lesson folder as {files}. Nothing was changed."
WRITTEN = "Put {files} in the lesson folder. The lesson file lists them when the lesson is built."
UNDO = (
    "To undo: delete {files} from the lesson folder, then build the lesson file again."
)
