from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from prf_qa.adwin import as_frame, daily_series, detect, detect_all
from prf_qa.clean import clean
from prf_qa.ingest import read_raw

SAMPLE = Path(__file__).parent / "fixtures" / "sample_2019.csv"
START = pd.Timestamp("2020-01-01")


def daily(values: np.ndarray, name: str = "accidents") -> pd.Series:
    return pd.Series(values, index=pd.date_range(START, periods=len(values)), name=name)


def noisy(mean: float, days: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).normal(mean, 10.0, days)


@pytest.mark.parametrize("seed", range(5))
def test_a_stable_series_has_no_change(seed: int) -> None:
    assert detect(daily(noisy(180.0, 730, seed))) == []


@pytest.mark.parametrize("seed", range(5))
def test_a_level_shift_is_found_soon_after_it_happens(seed: int) -> None:
    series = daily(np.concatenate([noisy(180.0, 365, seed), noisy(120.0, 365, seed + 100)]))
    shift = START + pd.Timedelta(days=365)

    changes = detect(series)

    assert changes
    first = changes[0]
    assert shift <= first.at <= shift + pd.Timedelta(days=30)
    assert first.series == "accidents"
    assert first.mean_before == pytest.approx(180.0, abs=2.0)
    assert first.mean_after == pytest.approx(120.0, abs=5.0)


@given(st.floats(min_value=0.0, max_value=1e6), st.integers(min_value=1, max_value=400))
def test_a_constant_series_never_changes(value: float, days: int) -> None:
    assert detect(daily(np.full(days, value))) == []


def test_skips_nulls_and_reads_in_time_order() -> None:
    values = np.concatenate([np.full(200, 10.0), np.full(200, 50.0)])
    series = daily(values)
    shuffled = series.sample(frac=1.0, random_state=0)
    with_gaps = pd.concat([shuffled, pd.Series([np.nan], index=[START], name="accidents")])

    assert detect(with_gaps) == detect(series)
    # ADWIN needs a few values of the new level before it is sure, so they end the old stretch.
    first = detect(series)[0]
    assert START + pd.Timedelta(days=200) <= first.at <= START + pd.Timedelta(days=210)
    assert first.mean_before == pytest.approx(10.0, abs=1.0)
    assert first.mean_after == 50.0


def test_a_smaller_delta_needs_stronger_evidence() -> None:
    series = daily(np.concatenate([noisy(180.0, 120, 1), noisy(172.0, 120, 2)]))

    assert len(detect(series, delta=1e-9)) <= len(detect(series, delta=0.2))


@pytest.fixture(scope="module")
def sample() -> pd.DataFrame:
    return clean(read_raw(SAMPLE))


def test_daily_series_sums_each_day(sample: pd.DataFrame) -> None:
    series = daily_series(sample)
    first_day = sample["data_hora"].dt.normalize().min()
    on_that_day = sample[sample["data_hora"].dt.normalize() == first_day]

    assert list(series.columns) == ["accidents", "deaths", "fatal_share"]
    assert series.loc[first_day, "accidents"] == len(on_that_day)
    assert series.loc[first_day, "deaths"] == on_that_day["mortos"].sum()
    assert series["accidents"].sum() == len(sample)
    assert series["fatal_share"].dropna().between(0.0, 1.0).all()


def test_a_day_without_accidents_has_no_fatal_share() -> None:
    frame = pd.DataFrame(
        {
            "data_hora": pd.to_datetime(["2020-01-01 10:00", "2020-01-03 11:00"]),
            "mortos": [1, 0],
            "classificacao_acidente": ["com vítimas fatais", "sem vítimas"],
        }
    )

    series = daily_series(frame)

    assert series["accidents"].tolist() == [1, 0, 1]
    assert series["fatal_share"].isna().tolist() == [False, True, False]
    assert series["fatal_share"].dropna().tolist() == [1.0, 0.0]


def test_detect_all_finds_a_drop_in_accidents_in_time_order() -> None:
    rng = np.random.default_rng(7)
    per_day = np.concatenate([rng.poisson(40, 300), rng.poisson(15, 300)])
    days = pd.date_range(START, periods=len(per_day))
    frame = pd.DataFrame(
        {
            "data_hora": np.repeat(days, per_day) + pd.Timedelta(hours=12),
            "mortos": 0,
            "classificacao_acidente": "sem vítimas",
        }
    )

    changes = detect_all(frame)
    table = as_frame(changes)

    assert changes[0].series == "accidents"
    assert table["at"].is_monotonic_increasing
    assert list(table.columns) == ["series", "at", "mean_before", "mean_after"]
    assert changes[0].mean_before > changes[0].mean_after
