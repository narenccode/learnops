"""Serving a module's built pages with security headers (PRD SEC-05).

Shared by the modules that serve a React build beside their API (Video, Grading), so the headers are
written once (CLAUDE.md: shared code lives in libs/). It reads no environment variable: each module
passes its own settings.
"""

from page_server.pages import (
    Pages,
    content_security_policy,
    frame_ancestors,
    https_origin,
)

__all__ = ["Pages", "content_security_policy", "frame_ancestors", "https_origin"]
