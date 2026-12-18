"""An unknown argument is refused without repeating its value (OPS-05, C-06; peer review of the
command line skeleton)."""

from __future__ import annotations

import pytest

from checker.cli import main


@pytest.mark.parametrize(
    "extra,named",
    [
        (["--token=s3cretvalue"], "--token"),
        (["--token", "s3cretvalue"], "--token"),
        (["input", "s3cretvalue"], "none"),
        (["--s3cretvalue/x"], "none"),
    ],
)
def test_an_unknown_argument_is_refused_without_its_value(
    extra: list[str], named: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["roles", "--dry-run", *extra])
    assert stopped.value.code == 2
    shown = capsys.readouterr()
    assert shown.out == ""
    assert f"Unknown option names: {named}." in shown.err
    assert "s3cretvalue" not in shown.err
