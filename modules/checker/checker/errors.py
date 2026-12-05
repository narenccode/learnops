"""Errors of the checker command line."""


class UsageError(Exception):
    """The command cannot run as asked. The command line prints the text and exits with 2."""
