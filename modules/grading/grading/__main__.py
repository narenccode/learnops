"""`python -m grading`: the grading command line."""

import sys

from .cli import main

raise SystemExit(main(sys.argv[1:]))
