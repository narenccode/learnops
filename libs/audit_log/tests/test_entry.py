import pytest

from audit_log.entry import AuditEntry, InvalidEntryError, check

# Direction override, zero width space, NEL, a C1 control, line and paragraph separators, byte order mark.
HIDDEN = [
    chr(number) for number in (0x202E, 0x200B, 0x85, 0x9B, 0x2028, 0x2029, 0xFEFF)
]
GOOD = {"actor": "7", "iss": "https://moodle.invalid", "lti_context_id": "42"}


def _entry(values: dict[str, str]) -> AuditEntry:
    return AuditEntry(
        "video", values["actor"], "a.b", values["iss"], values["lti_context_id"]
    )


@pytest.mark.parametrize("hidden", HIDDEN)
@pytest.mark.parametrize("name", list(GOOD))
def test_an_invisible_character_is_refused(name: str, hidden: str) -> None:
    values = {**GOOD, name: GOOD[name] + hidden}
    with pytest.raises(InvalidEntryError):
        check(_entry(values))


def test_ordinary_text_in_any_script_is_accepted() -> None:
    check(_entry({**GOOD, "actor": "पाठ-7"}))
