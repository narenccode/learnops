"""Strict YAML reading for the files the checker takes: --config and the role expectations."""

from collections.abc import Hashable
from pathlib import Path
from typing import Any

import yaml

from . import messages


class YamlProblem(Exception):
    """The file cannot be read. The text is a reason that never quotes the file."""


class _RepeatedKey(Exception):
    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


class _Loader(yaml.SafeLoader):
    """SafeLoader that refuses a repeated key instead of silently keeping the last value."""

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[Hashable, Any]:
        seen: set[str] = set()
        for key_node, _ in node.value:
            if isinstance(key_node, yaml.ScalarNode):
                if key_node.value in seen:
                    raise _RepeatedKey(key_node.value)
                seen.add(key_node.value)
        return super().construct_mapping(node, deep=deep)


def read_yaml(
    path: Path, *, max_bytes: int | None = None, aliases: bool = True
) -> object:
    """Return the plain data in `path`, or raise `YamlProblem`.

    `aliases=False` refuses `*name` references, which let a small file expand into a huge one.
    """
    try:
        with path.open("rb") as handle:
            raw = handle.read(-1 if max_bytes is None else max_bytes + 1)
        if max_bytes is not None and len(raw) > max_bytes:
            raise YamlProblem(messages.REASON_TOO_LARGE.format(limit=max_bytes))
        text = raw.decode("utf-8")
        if not aliases and any(
            isinstance(token, yaml.AliasToken)
            for token in yaml.scan(text, Loader=yaml.SafeLoader)
        ):
            raise YamlProblem(messages.REASON_ALIAS)
        # _Loader is a SafeLoader: it builds plain data only.
        loaded: object = yaml.load(text, Loader=_Loader)
        return loaded
    except YamlProblem:
        raise
    except OSError as error:
        reason = error.strerror or type(error).__name__
    except UnicodeDecodeError:
        reason = messages.REASON_NOT_UTF8
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        place = "" if mark is None else messages.REASON_PLACE.format(line=mark.line + 1)
        reason = messages.REASON_BAD_YAML.format(place=place)
    except _RepeatedKey as error:
        # Cut like an unknown key: what stands where a key belongs may be a pasted secret.
        reason = messages.REASON_REPEATED_KEY.format(key=error.key[:40])
    except Exception:
        # PyYAML also lets plain errors out (ValueError for 2026-02-30, KeyError or RecursionError
        # for other bad input). Their text can quote the file, so it is dropped.
        reason = messages.REASON_BAD_YAML.format(place="")
    raise YamlProblem(reason)
