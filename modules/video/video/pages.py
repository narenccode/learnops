"""Video's built pages, served with security headers (PRD SEC-05; design section 9).

The headers come from `libs/page_server`; this file only reads Video's settings. Images and media may
come from the media server (`MEDIA_BASE_URL`) only. `frame-ancestors` defaults to `'self'`: Moodle
cannot embed the pages. The guide decided (issue 112, 17 December 2026) that the supported launch is a
new window, so the default stays; `VIDEO_FRAME_ANCESTORS` (sites separated by spaces, each an https
address) is only for a later decision to embed.
"""

from __future__ import annotations

from collections.abc import Mapping

import page_server

from video.player.core import activity_hosts


def frame_ancestors(env: Mapping[str, str]) -> str:
    return page_server.frame_ancestors(env.get("VIDEO_FRAME_ANCESTORS", ""))


def content_security_policy(env: Mapping[str, str]) -> str:
    # The player's `url` cues (FR-X-12): only with the player on, only the listed hosts.
    on = env.get("FEATURE_PLAYER", "") == "true"
    return page_server.content_security_policy(
        framed_hosts=" ".join(sorted(activity_hosts(env))) if on else "",
        media_base_url=env.get("MEDIA_BASE_URL", ""),
        frame_sites=env.get("VIDEO_FRAME_ANCESTORS", ""),
    )


class Pages(page_server.Pages):
    def __init__(self, *, directory: str, env: Mapping[str, str]) -> None:
        super().__init__(directory=directory, policy=content_security_policy(env))
