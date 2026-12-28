"""FR-G-02 (part), design 4.3(c), T03: the schema of a course's check config (Q33).

The file `GRADING_CHECKS_DIR/<site>/<course_shortname>.yaml` names the commands a marking table may
call with `command:<name>`. Only Grading reads it, so the schema is private to this module (the
guide's ruling on #112, 17 December 2026). These tests cover the format only: the loader, the image
list and the sandbox are not here.

The examples are files, so a reviewer can read them (the invalid ones end in .txt, so the repository's YAML check\nin pre-commit does not stop on files that are broken on purpose): `check_config_examples/valid/*.yaml` must parse,
and each `invalid/*.txt` starts with `# field: <where the first problem is>`. Test data only: made-up
course, image and command names.
"""

from __future__ import annotations

import secrets
import time
from pathlib import Path

import pytest
from pydantic import ValidationError

from grading.check_config import (
    MAX_BRACKETS,
    MAX_BYTES,
    MAX_PROBLEMS,
    SCHEMA_ID,
    CheckConfig,
    CheckConfigError,
    parse_check_config,
)

EXAMPLES = Path(__file__).resolve().parent / "check_config_examples"
VALID = sorted((EXAMPLES / "valid").glob("*.yaml"))
INVALID = sorted((EXAMPLES / "invalid").glob("*.txt"))


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def expected_field(path: Path) -> str:
    first = read(path).splitlines()[0]
    assert first.startswith("# field: "), f"{path.name} has no '# field:' header"
    return first.removeprefix("# field: ")


def refused(text: str) -> CheckConfigError:
    with pytest.raises(CheckConfigError) as caught:
        parse_check_config(text)
    return caught.value


def test_there_are_examples_of_both_kinds() -> None:
    assert len(VALID) >= 4 and len(INVALID) >= 40


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.stem)
def test_a_valid_example_is_accepted(path: Path) -> None:
    config = parse_check_config(read(path))
    assert isinstance(config, CheckConfig)
    assert config.commands


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.stem)
def test_an_invalid_example_is_refused_at_the_field_it_names(path: Path) -> None:
    error = refused(read(path))
    assert error.problems[0].field == expected_field(path)
    assert error.problems[0].what


def test_the_full_example_is_read_into_its_fields() -> None:
    config = parse_check_config(read(EXAMPLES / "valid" / "full.yaml"))
    assert config.schema_id == SCHEMA_ID == "learnops.checks/v1"
    assert config.image == "python312"
    assert list(config.commands) == ["setup", "tests"]
    assert config.commands["setup"].argv == ("python", "-m", "compileall", "-q", ".")
    assert config.commands["setup"].timeout_s == 120
    assert config.commands["setup"].requires == ("bin:python",)
    assert config.commands["tests"].requires == ("bin:python", "python:pytest")
    assert config.starter_hashes == ("a" * 64, "0123456789abcdef" * 4)
    assert config.limits is not None
    assert (config.limits.cpus, config.limits.memory_mb) == (1, 1024)
    assert config.limits.total_timeout_s == 300


def test_a_loaded_config_cannot_be_changed_afterwards() -> None:
    # `frozen=True` alone stops only `config.image = ...`; the lists and the dict inside stayed open
    # to `append` and `clear` (Shraddha's review of #448), so a consumer could change a validated
    # config without another validation. The collections are tuples and a read-only mapping.
    config = parse_check_config(read(EXAMPLES / "valid" / "full.yaml"))
    command = config.commands["setup"]
    with pytest.raises(ValidationError):
        config.image = "other"
    with pytest.raises(ValidationError):
        command.timeout_s = 1
    with pytest.raises(AttributeError):
        command.argv.append("--bad")  # type: ignore[attr-defined]
    with pytest.raises(AttributeError):
        command.requires.clear()  # type: ignore[attr-defined]
    with pytest.raises(AttributeError):
        config.starter_hashes.append("0" * 64)  # type: ignore[attr-defined]
    with pytest.raises(AttributeError):
        config.commands.clear()  # type: ignore[attr-defined]
    with pytest.raises(TypeError):
        config.commands["extra"] = command  # type: ignore[index]
    with pytest.raises(TypeError):
        del config.commands["setup"]  # type: ignore[attr-defined]
    assert list(config.commands) == ["setup", "tests"]
    assert command.argv == ("python", "-m", "compileall", "-q", ".")


def test_the_same_text_gives_equal_configs() -> None:
    text = read(EXAMPLES / "valid" / "full.yaml")
    assert parse_check_config(text) == parse_check_config(text)


def test_what_is_optional_is_empty_when_left_out() -> None:
    config = parse_check_config(read(EXAMPLES / "valid" / "minimal.yaml"))
    assert config.starter_hashes == ()
    assert config.limits is None
    assert config.commands["setup"].requires == ()


def test_unknown_fields_are_ignored_and_not_kept() -> None:
    config = parse_check_config(
        read(EXAMPLES / "valid" / "unknown-fields-are-ignored.yaml")
    )
    assert not hasattr(config, "note")
    assert not hasattr(config.commands["setup"], "owner")
    assert config.limits is not None and config.limits.cpus == 2


def test_the_largest_allowed_values_are_accepted() -> None:
    config = parse_check_config(
        read(EXAMPLES / "valid" / "largest-allowed-values.yaml")
    )
    (command,) = config.commands.values()
    assert len(command.argv) == 32 and command.timeout_s == 600
    assert config.limits is not None
    assert (
        config.limits.cpus,
        config.limits.memory_mb,
        config.limits.total_timeout_s,
    ) == (2, 2048, 600)


def test_a_loaded_config_cannot_be_changed() -> None:
    config = parse_check_config(read(EXAMPLES / "valid" / "minimal.yaml"))
    with pytest.raises(Exception):
        config.image = "other"


# --- what the mentor or operator is told (PRD UI-05) ----------------------------------------------


def test_the_message_names_the_field_and_what_to_do() -> None:
    text = str(refused(read(EXAMPLES / "invalid" / "timeout-601.txt")))
    assert "commands.setup.timeout_s" in text
    assert "1 to 600" in text
    assert "Fix the file" in text


def test_a_value_from_the_file_is_never_repeated() -> None:
    marker = f"marker-{secrets.token_hex(6)}"  # made up for each run
    text = (
        f"schema: learnops.checks/v1\nimage: {marker}/x:1\ncommands:\n"
        "  setup:\n    argv: [make]\n    timeout_s: 5\n"
    )
    error = refused(text)
    assert error.problems[0].field == "image"
    assert marker not in str(error)
    assert all(marker not in p.what for p in error.problems)


def test_a_bad_command_name_is_made_safe_before_it_is_shown() -> None:
    """The name is the one thing of the file that the field path has to show, so a newline or a
    terminal escape in it must not reach a log or a screen, and a long one must not fill them."""
    base = (
        "schema: learnops.checks/v1\nimage: python312\ncommands:\n  {name}:\n"
        "    argv: [make]\n    timeout_s: 5\n"
    )
    cases = {
        '"setup\\n"': "commands.setup?",
        '"se\\e[31mtup"': "commands.se?[31mtup",
        '"' + "a" * 80 + '"': "commands." + "a" * 64 + "...",
    }
    for key, field in cases.items():
        error = refused(base.format(name=key))
        assert error.problems[0].field == field
        assert "\x1b" not in str(error)
        assert "setup\n" not in str(error)


def test_a_command_word_is_not_repeated_either() -> None:
    word = f"word{secrets.token_hex(6)}"
    text = (
        "schema: learnops.checks/v1\nimage: a\ncommands:\n"
        f"  setup:\n    argv: [{word}, 3]\n    timeout_s: 5\n"
    )
    assert word not in str(refused(text))


def test_every_problem_is_reported_up_to_a_limit() -> None:
    bad = "".join(
        f"  Bad{n}:\n    argv: [make]\n    timeout_s: 5\n"
        for n in range(MAX_PROBLEMS + 5)
    )
    error = refused("schema: learnops.checks/v1\nimage: a\ncommands:\n" + bad)
    assert len(error.problems) == MAX_PROBLEMS
    assert f"first {MAX_PROBLEMS}" in str(error)


def test_several_problems_are_all_listed() -> None:
    text = (
        "schema: learnops.checks/v2\nimage: a/b\ncommands:\n"
        "  setup:\n    argv: []\n    timeout_s: 0\n"
    )
    fields = [p.field for p in refused(text).problems]
    assert fields == [
        "schema",
        "image",
        "commands.setup.argv",
        "commands.setup.timeout_s",
    ]


def test_a_broken_yaml_file_names_the_line_not_the_content() -> None:
    error = refused(read(EXAMPLES / "invalid" / "not-yaml.txt"))
    assert error.problems[0].field == "file"
    assert "line" in error.problems[0].what
    assert "learnops.checks" not in str(error)


def test_a_file_that_is_too_large_is_refused_without_parsing_it() -> None:
    text = "# " + "x" * MAX_BYTES + "\nschema: learnops.checks/v1\n"
    error = refused(text)
    assert error.problems[0].field == "file"
    assert str(MAX_BYTES // 1024) in error.problems[0].what


def test_text_with_a_lone_surrogate_is_refused_with_a_message() -> None:
    # A lone surrogate cannot be written as UTF-8; only a lenient decode produces one.
    error = refused("schema: learnops.checks/v1\nimage: a\udc80\n")
    assert error.problems[0].field == "file"
    assert "UTF-8" in error.problems[0].what


def test_a_file_just_inside_the_size_limit_is_read() -> None:
    padding = "# " + "x" * 100 + "\n"
    base = read(EXAMPLES / "valid" / "minimal.yaml")
    text = padding * ((MAX_BYTES - len(base)) // len(padding)) + base
    assert len(text.encode()) <= MAX_BYTES
    assert parse_check_config(text).commands


def test_the_size_limit_counts_bytes_not_characters() -> None:
    text = "# " + "é" * (MAX_BYTES // 2) + "\nschema: learnops.checks/v1\n"
    assert len(text) < MAX_BYTES < len(text.encode())
    assert refused(text).problems[0].field == "file"


def test_the_file_is_never_repaired() -> None:
    # A timeout written as text is an error, not a number to guess: nothing is converted.
    error = refused(read(EXAMPLES / "invalid" / "timeout-as-text.txt"))
    assert error.problems[0].field == "commands.setup.timeout_s"


def test_no_other_kind_of_error_leaves_the_parser() -> None:
    limit = MAX_BRACKETS - 1
    # Closed, so the parser accepts the shape and only the depth is wrong: Python's own limit.
    deep = ("[" * limit + "]" * limit, "{a: " * limit + "1" + "}" * limit)
    for text in (
        "",
        "\x00",
        "[",
        "{a: b",
        "!!binary x",
        "a: &x [*x]",
        "--- \n--- \n",
        *deep,
    ):
        with pytest.raises(CheckConfigError):
            parse_check_config(text)


def test_two_documents_are_named_as_such() -> None:
    error = refused(read(EXAMPLES / "invalid" / "two-documents.txt"))
    assert "more than one" in error.problems[0].what


def test_nesting_far_deeper_than_the_parser_can_follow_is_refused_quickly() -> None:
    started = time.monotonic()
    for text in ("[" * 30000, "{a: " * 15000):
        error = refused(text)
        assert str(MAX_BRACKETS) in error.problems[0].what
    assert time.monotonic() - started < 5


def test_brackets_in_a_real_config_are_far_below_the_limit() -> None:
    text = read(EXAMPLES / "valid" / "full.yaml")
    assert text.count("[") + text.count("{") < MAX_BRACKETS // 10
