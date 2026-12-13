import shutil
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from prf_qa import report
from prf_qa.adwin import Change
from prf_qa.checks import RULES
from prf_qa.clean import clean
from prf_qa.ingest import read_raw

SAMPLE = Path(__file__).parent / "fixtures" / "sample_2019.csv"


@pytest.fixture(scope="module")
def sample() -> pd.DataFrame:
    return clean(read_raw(SAMPLE))


def next_year(frame: pd.DataFrame) -> pd.DataFrame:
    """The same accidents a year later, with every cause renamed."""
    return frame.assign(
        data_hora=frame["data_hora"] + pd.DateOffset(years=1),
        causa_acidente="uma causa nova",
    )


class TestFindFile:
    def test_prefers_the_zip(self, tmp_path: Path) -> None:
        (tmp_path / "datatran2019.csv").touch()
        (tmp_path / "datatran2019.zip").touch()

        assert report.find_file(2019, tmp_path) == tmp_path / "datatran2019.zip"

    def test_takes_a_csv(self, tmp_path: Path) -> None:
        (tmp_path / "datatran2019.csv").touch()

        assert report.find_file(2019, tmp_path) == tmp_path / "datatran2019.csv"

    def test_names_the_command_that_fetches_a_missing_year(self, tmp_path: Path) -> None:
        with pytest.raises(report.MissingFileError, match=r"prf-qa download 2018"):
            report.find_file(2018, tmp_path)


def test_load_year_reads_checks_and_cleans_a_zip(tmp_path: Path) -> None:
    with zipfile.ZipFile(tmp_path / "datatran2019.zip", "w") as archive:
        archive.write(SAMPLE, "datatran2019.csv")

    frame = report.load_year(2019, tmp_path)

    assert len(frame) == 300
    assert frame["data_hora"].dtype == "datetime64[us]"


def test_markdown_table_aligns_numbers_right() -> None:
    table = report.markdown_table(["Rule", "2019"], [["a", "1"], ["b", "22"]])

    assert table.splitlines() == [
        "| Rule | 2019 |",
        "| :--- | ---: |",
        "| a | 1 |",
        "| b | 22 |",
    ]


@pytest.fixture(scope="module")
def text(sample: pd.DataFrame) -> str:
    """The report of the sample alone."""
    return report.render(report.build({2019: sample}))


@pytest.fixture(scope="module")
def built(sample: pd.DataFrame) -> report.Report:
    """The sample and the same accidents a year later, given out of order."""
    return report.build({2020: next_year(sample), 2019: sample})


def test_markdown_table_takes_an_alignment() -> None:
    table = report.markdown_table(["a", "b", "c"], [], "lrl")

    assert table.splitlines()[1] == "| :--- | ---: | :--- |"


@pytest.mark.parametrize(
    ("failures", "share", "expected"),
    [
        (0, 0.0, "0"),
        (5, 0.00006, "5 (<0.1%)"),
        (16, 16 / 300, "16 (5.3%)"),
        (4572, 0.051, "4,572 (5.1%)"),
    ],
)
def test_counts_show_a_share_even_when_tiny(failures: int, share: float, expected: str) -> None:
    assert report._count(failures, share) == expected


class TestOneYear:
    def test_has_a_title_and_every_section(self, text: str) -> None:
        assert text.startswith("# PRF accident data 2019: quality and drift\n")
        for section in ["## Data quality", "## Drift between years", "## Change points"]:
            assert f"\n{section}\n" in text

    def test_lists_every_rule_with_counts_and_shares(self, text: str) -> None:
        assert "| Rows | 300 |" in text
        assert "| `people_sum` | 16 (5.3%) |" in text
        assert "| `outside_brazil` | 0 |" in text
        assert all(f"- `{rule.name}`: {rule.description}" in text for rule in RULES)

    def test_says_drift_needs_two_years(self, text: str) -> None:
        assert "Drift needs at least two years." in text

    def test_says_when_no_change_was_found(self, text: str) -> None:
        assert "No change found." in text


class TestTwoYears:
    def test_puts_years_in_order(self, built: report.Report) -> None:
        assert built.years == [2019, 2020]
        assert list(built.drift) == [(2019, 2020)]
        assert report.render(built).startswith("# PRF accident data 2019-2020:")

    def test_lists_the_drifting_columns_first(self, built: report.Report) -> None:
        section = report.drift_section(built)

        assert "| 2019→2020 | `causa_acidente` | PSI |" in section
        assert "| `uf` (psi) | 0.000 |" in section

    def test_marks_high_drift_in_bold(self, built: report.Report) -> None:
        section = report.drift_section(built)
        row = next(line for line in section.splitlines() if "`causa_acidente` (psi)" in line)

        assert row.count("**") == 2

    def test_says_when_nothing_drifts(self, sample: pd.DataFrame) -> None:
        same = report.build({2019: sample, 2020: sample})

        assert "No column drifts beyond the moderate threshold." in report.drift_section(same)


def test_marks_moderate_drift_in_italics(sample: pd.DataFrame) -> None:
    # 50/50 against 70/30: PSI = 0.2 ln(1.4) + 0.2 ln(1 / 0.6) = 0.169, moderate.
    def split(share_of_a: float) -> list[str]:
        cut = round(len(sample) * share_of_a)
        return ["a"] * cut + ["b"] * (len(sample) - cut)

    before = sample.assign(causa_acidente=split(0.5))
    after = sample.assign(causa_acidente=split(0.7))

    section = report.drift_section(report.build({2019: before, 2020: after}))

    assert "| `causa_acidente` (psi) | *0.169* |" in section
    assert "| 2019→2020 | `causa_acidente` | PSI | 0.169 | moderate |" in section


def test_lists_change_points(sample: pd.DataFrame) -> None:
    built = report.build({2019: sample})
    change = Change("accidents", pd.Timestamp("2020-03-26"), 182.15, 138.04)
    with_change = report.Report(built.rows, built.quality, built.drift, [change])

    section = report.changes_section(with_change)

    assert "| 2020-03-26 | `accidents` | 182.15 | 138.04 |" in section


def test_find_file_ignores_other_years(tmp_path: Path) -> None:
    shutil.copy(SAMPLE, tmp_path / "datatran2019.csv")

    with pytest.raises(report.MissingFileError):
        report.find_file(2020, tmp_path)
