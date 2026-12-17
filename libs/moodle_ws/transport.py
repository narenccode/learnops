"""How the client reaches Moodle.

The Protocol every transport implements; http_transport.py has the real one. A transport maps
Moodle's answers to the classes in errors.py and alone sends the token.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

from .config import SiteSettings


class MoodleTransport(Protocol):
    def call(
        self, settings: SiteSettings, function: str, params: Mapping[str, Any]
    ) -> Any: ...
