from pathlib import Path

import pytest
from commit_msg_lint import lint, main


@pytest.mark.parametrize(
    "message",
    [
        "feat: download the yearly accident file",
        "test(clean): cover coordinates with a decimal comma",
        "feat!: rename the report columns",
        "docs: explain the tests\n\nAdds a table to the README.",
        "Merge pull request #18 from IgorBLQ/chore/scaffold",
        'Revert "feat: download the yearly accident file"',
        "fix: short title\n\n# Please enter the commit message for your changes.",
        "fix: title\n\nbody\n# ------------------------ >8 ------------------------\n" + "x" * 200,
    ],
)
def test_valid_messages(message: str) -> None:
    assert lint(message) == []


@pytest.mark.parametrize(
    ("message", "expected_error"),
    [
        ("", "empty"),
        ("# only a comment", "empty"),
        ("Corrige a leitura do CSV", "must look like"),
        ("fixed: something", 'type "fixed"'),
        ("fix: Read the file again", "lowercase"),
        ("fix: read the file again.", "period"),
        ("fix: corrige a leitura da coordenação", "ASCII"),
        ("fix: " + "a" * 80, "maximum is 72"),
        ("fix: title\nbody without blank line", "blank line"),
        ("fix: title\n\n" + "b" * 101, "line 3"),
    ],
)
def test_invalid_messages(message: str, expected_error: str) -> None:
    errors = lint(message)

    assert any(expected_error in error for error in errors), errors


def test_main_accepts_a_valid_message_file(tmp_path: Path) -> None:
    message_file = tmp_path / "COMMIT_EDITMSG"
    message_file.write_text("ci: lint commit messages\n", encoding="utf-8")

    assert main(["commit_msg_lint.py", str(message_file)]) == 0


def test_main_reports_errors_and_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    message_file = tmp_path / "COMMIT_EDITMSG"
    message_file.write_text("update stuff\n", encoding="utf-8")

    assert main(["commit_msg_lint.py", str(message_file)]) == 1
    assert "must look like" in capsys.readouterr().err


def test_main_without_a_file_prints_usage(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["commit_msg_lint.py"]) == 2
    assert "usage" in capsys.readouterr().err
