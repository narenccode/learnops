"""The text a hosted transport sends, built in one place.

The transports send it and the spend guard prices it (providers/hosted.py max_cost_usd), so the
estimate before a call and the request itself cannot drift apart. Changing what a transport sends
means changing it here.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Final

# Tokens added on top of the text for the provider's own message framing, chat template and any JSON-mode
# instruction it adds. Chat templates add a handful of tokens per message; this is far above that. It is
# an allowance, not a measurement: usage is read from the provider's answer and recorded after each call.
FRAMING_ALLOWANCE_TOKENS: Final = 1024


def schema_text(output_schema: Mapping[str, Any]) -> str:
    return json.dumps(dict(output_schema), ensure_ascii=False, sort_keys=True)


def system_text(prompt: str, output_schema: Mapping[str, Any]) -> str:
    # The schema goes into the instruction too: a JSON mode alone does not say which JSON.
    return f"{prompt}\n\nAnswer with one JSON object that matches this JSON Schema:\n{schema_text(output_schema)}"


def user_text(inputs: Mapping[str, Any]) -> str:
    return json.dumps(dict(inputs), ensure_ascii=False, sort_keys=True)


def input_bytes(
    prompt: str, inputs: Mapping[str, Any], output_schema: Mapping[str, Any]
) -> int:
    """UTF-8 bytes of everything a transport sends as text. The schema is counted a second time
    because Gemini also sends it as its own request field. A token is never shorter than one byte, so
    the token count of this text is at most this number."""
    parts = (
        system_text(prompt, output_schema),
        user_text(inputs),
        schema_text(output_schema),
    )
    return sum(len(part.encode("utf-8")) for part in parts)
