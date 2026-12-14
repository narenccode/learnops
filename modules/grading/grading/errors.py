"""Errors of the grading command line."""


class UsageError(Exception):
    """The command line or the --config file is wrong. Exit code 2; the message says what to do."""
