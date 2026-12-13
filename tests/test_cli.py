import shutil
import zipfile
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from prf_qa import cli, ingest
from prf_qa.cli import app, parse_years

SAMPLE = Path(__file__).parent / "fixtures" / "sample_2019.csv"

runner = CliRunner()


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    shutil.copy(SAMPLE, tmp_path / "datatran2019.csv")
    return tmp_path


class TestParseYears:
    @pytest.mark.parametrize(
        ("values", "expected"),
        [
            (["2019"], [2019]),
            (["2017-2019"], [2017, 2018, 2019]),
            (["2021", "2017-2018", "2018"], [2017, 2018, 2021]),
        ],
    )
    def test_reads_years_and_ranges(self, values: list[str], expected: list[int]) -> None:
        assert parse_years(values) == expected

    @pytest.mark.parametrize("value", ["abc", "2019-", "-2019", "2019-20x", "١٢٣٤"])
    def test_rejects_what_is_not_a_year(self, value: str) -> None:
        with pytest.raises(typer.BadParameter, match="not a year"):
            parse_years([value])

    def test_rejects_a_backward_range(self) -> None:
        with pytest.raises(typer.BadParameter, match="ends before it starts"):
            parse_years(["2020-2017"])


def test_help_lists_every_command() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert all(name in result.output for name in ["download", "check", "drift", "report"])


def test_check_prints_the_quality_table(data_dir: Path) -> None:
    result = runner.invoke(app, ["check", "2019", "--data-dir", str(data_dir)])

    assert result.exit_code == 0
    assert "| `people_sum` | 16 (5.3%) |" in result.stdout
    assert "2019: 300 rows" in result.stderr


def test_drift_prints_drift_and_change_points(data_dir: Path) -> None:
    shutil.copy(data_dir / "datatran2019.csv", data_dir / "datatran2020.csv")

    result = runner.invoke(app, ["drift", "2019-2020", "--data-dir", str(data_dir)])

    assert result.exit_code == 0
    assert "No column drifts beyond the moderate threshold." in result.stdout
    assert "## Change points" in result.stdout


def test_report_writes_the_markdown_file(data_dir: Path, tmp_path: Path) -> None:
    out = tmp_path / "out" / "report.md"

    result = runner.invoke(app, ["report", "2019", "--data-dir", str(data_dir), "--out", str(out)])

    assert result.exit_code == 0
    assert result.stdout.strip() == str(out)
    assert out.read_text(encoding="utf-8").startswith("# PRF accident data 2019:")


def test_a_missing_year_is_a_usage_error(data_dir: Path) -> None:
    result = runner.invoke(app, ["check", "2018", "--data-dir", str(data_dir)])

    assert result.exit_code == cli.USAGE_ERROR
    assert "run `prf-qa download 2018`" in result.stderr


def test_a_bad_year_is_a_usage_error(data_dir: Path) -> None:
    result = runner.invoke(app, ["check", "twenty", "--data-dir", str(data_dir)])

    assert result.exit_code == cli.USAGE_ERROR
    assert "not a year" in result.stderr


def test_a_file_that_breaks_the_contract_fails(data_dir: Path) -> None:
    path = data_dir / "datatran2019.csv"
    lines = path.read_bytes().split(b"\r\n")
    lines[1] = lines[1].replace(b";", b";x", 1)
    path.write_bytes(b"\r\n".join(lines))

    result = runner.invoke(app, ["check", "2019", "--data-dir", str(data_dir)])

    assert result.exit_code == cli.CONTRACT_BROKEN
    assert "breaks the raw contract" in result.stderr
    assert "data_inversa" in result.stderr


def test_a_file_that_cannot_be_read_fails(tmp_path: Path) -> None:
    with zipfile.ZipFile(tmp_path / "datatran2019.zip", "w") as archive:
        archive.writestr("a.csv", "")
        archive.writestr("b.csv", "")

    result = runner.invoke(app, ["check", "2019", "--data-dir", str(tmp_path)])

    assert result.exit_code == cli.CONTRACT_BROKEN
    assert "cannot read the 2019 file" in result.stderr


class TestDownload:
    def test_prints_the_path_of_each_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fake_download(year: int, data_dir: Path) -> Path:
            return data_dir / f"datatran{year}.zip"

        monkeypatch.setattr(ingest, "download", fake_download)

        result = runner.invoke(app, ["download", "2019-2020", "--data-dir", str(tmp_path)])

        assert result.exit_code == 0
        assert result.stdout.split() == [
            str(tmp_path / "datatran2019.zip"),
            str(tmp_path / "datatran2020.zip"),
        ]

    def test_an_unknown_year_is_a_usage_error(self, tmp_path: Path) -> None:
        result = runner.invoke(app, ["download", "1990", "--data-dir", str(tmp_path)])

        assert result.exit_code == cli.USAGE_ERROR
        assert "no PRF accident file is known for 1990" in result.stderr

    def test_a_page_that_is_not_a_zip_fails(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def quota_page(year: int, data_dir: Path) -> Path:
            raise ingest.DownloadError("the download for 2019 is not a zip file")

        monkeypatch.setattr(ingest, "download", quota_page)

        result = runner.invoke(app, ["download", "2019", "--data-dir", str(tmp_path)])

        assert result.exit_code == cli.CONTRACT_BROKEN
        assert "not a zip file" in result.stderr
