"""End-to-end tests: run the installed ``prf-qa`` command on the committed fixture, offline.

The other tests call the code in-process; these start the real executable, so they also cover
the entry point, the exit codes a shell sees and the files left on disk.
"""

import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

SAMPLE = Path(__file__).parent / "fixtures" / "sample_2019.csv"
PRF_QA = Path(sys.executable).with_name("prf-qa")


def run(*args: str | Path, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PRF_QA, *map(str, args)],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    """A project folder with 2019 as the CSV fixture and 2020 as the same rows, zipped.

    The 2020 copy only moves the dates a year ahead, so its weekdays no longer match.
    """
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "datatran2019.csv").write_bytes(SAMPLE.read_bytes())
    with zipfile.ZipFile(raw / "datatran2020.zip", "w") as archive:
        archive.writestr("datatran2020.csv", SAMPLE.read_bytes().replace(b";2019-", b";2020-"))
    return tmp_path


def test_the_entry_point_is_installed() -> None:
    assert PRF_QA.exists()


def test_report_writes_every_section(workdir: Path) -> None:
    result = run("report", "2019-2020", cwd=workdir)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(Path("reports/report.md"))
    assert "2019: 300 rows" in result.stderr
    assert "2020: 300 rows" in result.stderr

    text = (workdir / "reports" / "report.md").read_text(encoding="utf-8")
    sections = [line for line in text.splitlines() if line.startswith("#")]
    assert sections == [
        "# PRF accident data 2019-2020: quality and drift",
        "## Data quality",
        "## Drift between years",
        "## Change points",
    ]
    assert "| Rows | 300 | 300 |" in text
    assert "| `weekday_mismatch` | 0 | 300 (100.0%) |" in text
    assert "| `people_sum` | 16 (5.3%) | 16 (5.3%) |" in text
    assert "No column drifts beyond the moderate threshold." in text
    assert "| `causa_acidente` (psi) | 0.000 |" in text


def test_report_goes_where_out_says(workdir: Path) -> None:
    result = run("report", "2019", "--out", "elsewhere/q.md", cwd=workdir)

    assert result.returncode == 0, result.stderr
    assert (workdir / "elsewhere" / "q.md").read_text(encoding="utf-8").startswith("# PRF")
    assert not (workdir / "reports").exists()


def test_check_and_drift_print_their_sections(workdir: Path) -> None:
    check = run("check", "2019", "2020", cwd=workdir)
    drift = run("drift", "2019-2020", cwd=workdir)

    assert (check.returncode, drift.returncode) == (0, 0)
    assert check.stdout.startswith("## Data quality")
    assert "## Drift between years" in drift.stdout
    assert "## Change points" in drift.stdout


def test_a_missing_year_exits_with_2_and_writes_nothing(workdir: Path) -> None:
    result = run("report", "2018-2019", cwd=workdir)

    assert result.returncode == 2
    assert "run `prf-qa download 2018`" in result.stderr
    assert not (workdir / "reports").exists()


def test_a_file_that_breaks_the_contract_exits_with_1(workdir: Path) -> None:
    path = workdir / "data" / "raw" / "datatran2019.csv"
    path.write_bytes(path.read_bytes().replace(b";2019-01-01;", b";2019-13-01;", 1))

    result = run("check", "2019", cwd=workdir)

    assert result.returncode == 1
    assert "the 2019 file breaks the raw contract" in result.stderr
    assert "data_inversa" in result.stderr


def test_a_bad_argument_exits_with_2(workdir: Path) -> None:
    result = run("check", "last-year", cwd=workdir)

    assert result.returncode == 2
    assert "not a year" in result.stderr
