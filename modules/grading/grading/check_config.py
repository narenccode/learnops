"""The course's check config for `command:<name>` checks (PRD C3.5, design 4.3(c), Q33; test T03).

A YAML file per course on the tools host, `GRADING_CHECKS_DIR/<site>/<course_shortname>.yaml`,
written by the course staff or the operator, never read from a learner's repository. It names the
commands a marking table may call: `command:setup` runs the `setup` entry and nothing else.

    schema: learnops.checks/v1
    image: python312            # a name from the configured list of check images, never an address
    commands:
      setup:
        argv: ["python", "-m", "compileall", "-q", "."]    # a list, never a shell string
        timeout_s: 120
        requires: ["bin:python"]                            # optional
    starter_hashes: []          # optional: SHA-256 of the raw bytes of starter files, for similarity
    limits: {memory_mb: 1024}   # optional: can only lower the platform limits

This module is only the format: it turns the text of the file into a `CheckConfig`, or says what is
wrong. It reads no file, looks no image up and runs nothing; the loader (Student 3) does those. The
schema is private to Grading (the guide's ruling on #112, 17 December 2026): one module reads it, so
it is not a contract.

The text is untrusted configuration. It is cut at `MAX_BYTES`; YAML anchors, aliases, repeated names
and a second document are refused, because a repeated command name would silently replace the first
and aliases can multiply a small file into a huge one; brackets are counted, because deeply nested
ones make the parser very slow; nothing is converted (a timeout written as
text is an error, not a number to guess); fields this version does not know are ignored, as every
reader of a versioned file does. The messages name the field and what is allowed, and never repeat a
value from the file, which may hold a secret pasted by mistake.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Annotated, Any, Final, Literal

import yaml
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
)

from . import messages

SCHEMA_ID: Final = "learnops.checks/v1"
MAX_BYTES: Final = 64 * 1024
MAX_PROBLEMS: Final = 10
# The pure-Python YAML parser takes tens of seconds on 64 KiB of nested brackets; a real config has a few dozen.
MAX_BRACKETS: Final = 500

# The platform limits of PRD C3.5: a course may lower them and never raise them.
PLATFORM_CPUS: Final = 2
PLATFORM_MEMORY_MB: Final = 2048
PLATFORM_TOTAL_TIMEOUT_S: Final = 600

# These patterns end in `$` and rely on pydantic's Rust regex engine, where `$` matches only at the
# true end of the text (Python's `re` would also accept a final newline). Do not change them to
# `\Z`: that engine does not support it. The tests with a newline suffix guard this.
_COMMAND_NAME: Final = r"^[a-z][a-z0-9_-]{0,63}$"
_IMAGE_NAME: Final = (
    r"^[a-z0-9][a-z0-9._-]{0,63}$"  # no "/", ":" or "@": not an address
)
_REQUIRES: Final = r"^(bin|python):[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$"
_SHA256: Final = r"^[0-9a-f]{64}$"
_NO_NUL: Final = r"^[^\x00]+$"  # a NUL cannot be passed to a program

CommandName = Annotated[str, StringConstraints(pattern=_COMMAND_NAME)]
Word = Annotated[str, StringConstraints(min_length=1, pattern=_NO_NUL)]
Requirement = Annotated[str, StringConstraints(pattern=_REQUIRES)]
Sha256 = Annotated[str, StringConstraints(pattern=_SHA256)]


def _list_to_tuple(value: object) -> object:
    """YAML gives lists and strict mode wants tuples. Only a list is converted, so a string, a number
    or a mapping where a list belongs is still refused, and every item is still checked strictly."""
    return tuple(value) if isinstance(value, list) else value


def _read_only(value: dict[str, Any]) -> Mapping[str, Any]:
    return MappingProxyType(value)


class _Strict(BaseModel):
    # strict: "120" is not 120 and true is not 1; the file is never repaired. Unknown fields are
    # ignored (a reader ignores what a newer writer adds); frozen: a loaded config is a fact. `frozen`
    # alone stops only `config.image = ...`, so the lists are tuples and the commands a read-only mapping.
    model_config = ConfigDict(extra="ignore", frozen=True, strict=True)


class Command(_Strict):
    argv: Annotated[
        tuple[Word, ...],
        BeforeValidator(_list_to_tuple),
        Field(min_length=1, max_length=32),
    ]
    timeout_s: Annotated[int, Field(ge=1, le=600)]
    requires: Annotated[tuple[Requirement, ...], BeforeValidator(_list_to_tuple)] = ()


class Limits(_Strict):
    cpus: Annotated[int, Field(ge=1, le=PLATFORM_CPUS)] | None = None
    memory_mb: Annotated[int, Field(ge=1, le=PLATFORM_MEMORY_MB)] | None = None
    total_timeout_s: Annotated[int, Field(ge=1, le=PLATFORM_TOTAL_TIMEOUT_S)] | None = (
        None
    )


class CheckConfig(_Strict):
    # `schema` is the name in the file; BaseModel already has an attribute of that name.
    schema_id: Literal["learnops.checks/v1"] = Field(alias="schema")
    image: Annotated[str, StringConstraints(pattern=_IMAGE_NAME)]
    commands: Annotated[
        Mapping[CommandName, Command], Field(min_length=1), AfterValidator(_read_only)
    ]
    starter_hashes: Annotated[tuple[Sha256, ...], BeforeValidator(_list_to_tuple)] = ()
    limits: Limits | None = None


@dataclass(frozen=True)
class Problem:
    """One thing to fix: where (`commands.setup.timeout_s`, or `file`) and what is allowed."""

    field: str
    what: str

    def __str__(self) -> str:
        return messages.CHECK_CONFIG_PROBLEM.format(field=self.field, what=self.what)


class CheckConfigError(Exception):
    """The text is not a usable check config. `problems` are the first `MAX_PROBLEMS`; the text of
    the exception says what to do (PRD UI-05)."""

    def __init__(self, problems: list[Problem]) -> None:
        self.problems = tuple(problems[:MAX_PROBLEMS])
        shown = " ".join(str(problem) for problem in self.problems)
        if len(problems) > MAX_PROBLEMS:
            shown += " " + messages.CHECK_CONFIG_TRUNCATED.format(limit=MAX_PROBLEMS)
        super().__init__(messages.CHECK_CONFIG_INVALID.format(problems=shown))


def parse_check_config(text: str) -> CheckConfig:
    """The check config in `text`, or `CheckConfigError` saying what to fix."""
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError:  # a lone surrogate, which only a lenient decode produces
        raise _file(messages.CHECK_CONFIG_NOT_UTF8) from None
    if size > MAX_BYTES:
        raise _file(
            messages.CHECK_CONFIG_FILE_TOO_LARGE.format(limit=MAX_BYTES // 1024)
        )
    if text.count("[") + text.count("{") > MAX_BRACKETS:
        raise _file(messages.CHECK_CONFIG_TOO_MANY_BRACKETS.format(limit=MAX_BRACKETS))
    document = _load(text)
    try:
        return CheckConfig.model_validate(document)
    except ValidationError as error:
        raise CheckConfigError(_problems(error)) from None


# --- reading the YAML ---------------------------------------------------------------------------


class _DuplicateKey(Exception):
    def __init__(self, line: int) -> None:
        super().__init__(line)
        self.line = line


class _Loader(yaml.SafeLoader):
    """The safe loader, except that a name written twice in one mapping is an error."""

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[Any, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            try:
                if key in seen:
                    raise _DuplicateKey(key_node.start_mark.line + 1)
                seen.add(key)
            except TypeError:  # a key that cannot be hashed: the safe loader reports it
                break
        return super().construct_mapping(node, deep)


def _file(what: str) -> CheckConfigError:
    return CheckConfigError([Problem(messages.CHECK_CONFIG_FILE, what)])


def _line_of(error: yaml.YAMLError) -> str:
    mark = getattr(error, "problem_mark", None)
    if mark is None:
        return messages.CHECK_CONFIG_NOT_YAML_NO_LINE
    return messages.CHECK_CONFIG_NOT_YAML.format(line=mark.line + 1)


def _screen(text: str) -> None:
    """Refuse what a check config never needs, before anything is built from it."""
    documents = 0
    for event in yaml.parse(text, Loader=yaml.SafeLoader):
        if isinstance(event, yaml.DocumentStartEvent):
            documents += 1
            if documents > 1:
                raise _file(messages.CHECK_CONFIG_SEVERAL_DOCUMENTS)
        if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None):
            line = event.start_mark.line + 1
            raise _file(messages.CHECK_CONFIG_ANCHOR.format(line=line))


def _load(text: str) -> object:
    try:
        _screen(text)
        return yaml.load(text, Loader=_Loader)  # noqa: S506 - a subclass of SafeLoader
    except _DuplicateKey as error:
        raise _file(
            messages.CHECK_CONFIG_DUPLICATE_KEY.format(line=error.line)
        ) from None
    except yaml.YAMLError as error:
        raise _file(_line_of(error)) from None
    except RecursionError:
        raise _file(messages.CHECK_CONFIG_NOT_YAML_NO_LINE) from None


# --- saying what is wrong -----------------------------------------------------------------------

_LISTS = frozenset({"argv", "requires", "starter_hashes"})


_SHOWN_LONGEST = 64


def _shown(name: str) -> str:
    """A name from the file, made safe to print. A newline or a terminal escape becomes `?` and a long
    name is cut, so a file cannot write into a log or a screen, or fill it."""
    clean = "".join(char if char.isprintable() else "?" for char in name)
    return clean if len(clean) <= _SHOWN_LONGEST else clean[:_SHOWN_LONGEST] + "..."


def _path(location: tuple[int | str, ...]) -> str:
    """`commands.setup.argv[1]`: an index counts only inside a list, so a command named `1` is
    `commands.1`. A name from the file is shown through `_shown`."""
    path = ""
    previous: int | str | None = None
    for part in location:
        if part == "[key]":
            continue
        if type(part) is int and previous in _LISTS:
            path += f"[{part}]"
        else:
            name = _shown(str(part))
            path += f".{name}" if path else name
        previous = part
    return path or messages.CHECK_CONFIG_FILE


def _what(kind: str, location: tuple[int | str, ...]) -> str:
    hints = messages.CHECK_CONFIG_HINTS
    if kind == "missing":
        return messages.CHECK_CONFIG_REQUIRED
    if location and location[-1] == "[key]":
        return hints["command name"]
    if not location:
        return messages.CHECK_CONFIG_ROOT
    if kind == "model_type" and len(location) == 2 and location[0] == "commands":
        return hints["command"]
    last = next((part for part in reversed(location) if isinstance(part, str)), "")
    return hints.get(last, messages.CHECK_CONFIG_NOT_VALID)


def _problems(error: ValidationError) -> list[Problem]:
    found: list[Problem] = []
    for item in error.errors(include_input=False, include_url=False):
        location = tuple(item["loc"])
        found.append(Problem(_path(location), _what(item["type"], location)))
    return found
