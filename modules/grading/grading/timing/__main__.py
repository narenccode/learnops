"""`python -m grading.timing`: see cli.py."""

import sys

from .cli import main

raise SystemExit(main(sys.argv[1:]))
