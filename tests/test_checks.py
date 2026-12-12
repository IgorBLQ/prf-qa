from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pytest

from prf_qa.checks import RULES, missing_by_column, run_checks
from prf_qa.clean import clean
from prf_qa.ingest import read_raw

SAMPLE = Path(__file__).parent / "fixtures" / "sample_2019.csv"
YEAR = 2019
RULE_NAMES = [rule.name for rule in RULES]
ROW_1 = pd.Index([1])


@pytest.fixture(scope="module")
def sample() -> pd.DataFrame:
    return clean(read_raw(SAMPLE))


@pytest.fixture
def good(sample: pd.DataFrame) -> pd.DataFrame:
    """Three real rows that pass every rule."""
    flagged = pd.Series(False, index=sample.index)
    for rule in RULES:
        flagged |= rule.find(sample, YEAR)
    return sample[~flagged].head(3).reset_index(drop=True)


def results_by_name(frame: pd.DataFrame, year: int = YEAR) -> dict[str, list[int]]:
    return {r.rule.name: r.offending.index.tolist() for r in run_checks(frame, year)}


def test_every_rule_has_a_distinct_name() -> None:
    assert len(set(RULE_NAMES)) == len(RULE_NAMES)


def test_good_rows_pass_every_rule(good: pd.DataFrame) -> None:
    assert len(good) == 3
    assert all(not rows for rows in results_by_name(good).values())


def set_value(
    column: str, value: float | str | pd.Timestamp | None
) -> Callable[[pd.DataFrame], None]:
    def change(frame: pd.DataFrame) -> None:
        frame[column] = frame[column].astype(object)
        frame.loc[ROW_1, column] = value
        frame[column] = frame[column].infer_objects()

    return change


def copy_row_0_place_and_time(frame: pd.DataFrame) -> None:
    for column in ["data_hora", "uf", "br", "km"]:
        frame.loc[ROW_1, column] = frame.loc[pd.Index([0]), column].to_numpy()


def shift_date_by_one_day(frame: pd.DataFrame) -> None:
    frame["data_hora"] = frame["data_hora"].where(
        frame.index != 1, frame["data_hora"] + pd.Timedelta(days=1)
    )


def add_one(column: str) -> Callable[[pd.DataFrame], None]:
    def change(frame: pd.DataFrame) -> None:
        frame[column] = frame[column] + (frame.index == 1).astype("int64")

    return change


def class_as_fatal_without_deaths(frame: pd.DataFrame) -> None:
    frame.loc[1, "mortos"] = 0
    frame.loc[1, "classificacao_acidente"] = "com vítimas fatais"


@pytest.mark.parametrize(
    ("rule", "break_row_1", "also_flagged"),
    [
        ("missing_values", set_value("uop", None), []),
        ("possible_duplicates", copy_row_0_place_and_time, [0]),
        ("outside_brazil", set_value("latitude", -1033382874.0), []),
        ("outside_brazil", set_value("longitude", 0.0), []),
        ("impossible_km", set_value("km", 9999.0), []),
        ("impossible_km", set_value("km", -1.0), []),
        ("date_outside_year", set_value("data_hora", pd.Timestamp("2020-01-01 10:00")), []),
        ("weekday_mismatch", shift_date_by_one_day, []),
        ("injured_sum", add_one("feridos_leves"), []),
        ("people_sum", add_one("pessoas"), []),
        ("class_vs_deaths", class_as_fatal_without_deaths, []),
        ("class_vs_deaths", set_value("mortos", 2), []),
    ],
)
def test_a_broken_row_is_flagged_by_its_rule(
    good: pd.DataFrame,
    rule: str,
    break_row_1: Callable[[pd.DataFrame], None],
    also_flagged: list[int],
) -> None:
    break_row_1(good)

    flagged = results_by_name(good)

    assert flagged[rule] == sorted([1, *also_flagged])


def test_a_result_counts_and_measures_its_failures(good: pd.DataFrame) -> None:
    add_one("pessoas")(good)
    result = next(r for r in run_checks(good, YEAR) if r.rule.name == "people_sum")

    assert (result.checked, result.failures, result.passed) == (3, 1, False)
    assert result.share == pytest.approx(1 / 3)
    assert result.offending.index.tolist() == [1]


def test_an_empty_frame_passes_with_a_zero_share(good: pd.DataFrame) -> None:
    results = run_checks(good.iloc[0:0], YEAR)

    assert all(r.passed and r.share == 0.0 for r in results)


def test_missing_by_column_counts_only_columns_with_gaps(good: pd.DataFrame) -> None:
    good.loc[0, "uop"] = None
    good.loc[1, "uop"] = None
    good.loc[2, "regional"] = None

    assert missing_by_column(good).to_dict() == {"uop": 2, "regional": 1}


def test_the_real_sample_has_the_known_problems(sample: pd.DataFrame) -> None:
    failures = {r.rule.name: r.failures for r in run_checks(sample, YEAR)}

    assert failures["missing_values"] > 0
    assert failures["people_sum"] > 0
    assert failures["date_outside_year"] == 0
    assert failures["weekday_mismatch"] == 0
