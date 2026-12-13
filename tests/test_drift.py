import math
from pathlib import Path

import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from prf_qa.clean import clean
from prf_qa.drift import (
    DRIFT_CATEGORIES,
    DRIFT_NUMBERS,
    EPSILON,
    KS_THRESHOLDS,
    PSI_THRESHOLDS,
    Level,
    as_frame,
    compare,
    ks,
    level,
    psi,
    shares,
)
from prf_qa.ingest import read_raw

SAMPLE = Path(__file__).parent / "fixtures" / "sample_2019.csv"

categories = st.lists(st.sampled_from(["a", "b", "c", "d"]), min_size=1, max_size=50).map(
    lambda values: pd.Series(values, dtype=str)
)


def series(*values: str | None) -> pd.Series:
    return pd.Series(values, dtype=str)


class TestPsiProperties:
    @given(categories)
    def test_is_zero_for_the_same_sample(self, sample: pd.Series) -> None:
        assert psi(sample, sample) == pytest.approx(0.0, abs=1e-12)

    @given(categories, categories)
    def test_is_never_negative(self, before: pd.Series, after: pd.Series) -> None:
        assert psi(before, after) >= 0.0

    @given(categories, categories)
    def test_is_symmetric(self, before: pd.Series, after: pd.Series) -> None:
        assert psi(before, after) == pytest.approx(psi(after, before))

    @given(categories)
    def test_ignores_order_and_scale(self, sample: pd.Series) -> None:
        shuffled_and_doubled = pd.concat([sample, sample[::-1]], ignore_index=True)

        assert psi(sample, shuffled_and_doubled) == pytest.approx(0.0, abs=1e-12)


class TestPsiValues:
    def test_known_distributions(self) -> None:
        # 50/50 against 75/25: 0.25 * ln(1.5) + (-0.25) * ln(0.5)
        expected = 0.25 * math.log(1.5) - 0.25 * math.log(0.5)

        assert psi(series("a", "a", "b", "b"), series("a", "a", "a", "b")) == pytest.approx(
            expected
        )

    def test_a_category_that_disappears_gives_a_finite_high_value(self) -> None:
        value = psi(series("a", "b"), series("a", "a"))

        assert math.isfinite(value)
        assert level(value, PSI_THRESHOLDS) is Level.HIGH
        assert value == pytest.approx(
            (1 - 0.5) * math.log(1 / 0.5) + (EPSILON - 0.5) * math.log(EPSILON / 0.5)
        )

    def test_missing_values_count_as_a_category(self) -> None:
        assert psi(series("a", None), series("a", "a")) > 0
        assert shares(series("a", None)).to_dict() == {"a": 0.5, "<missing>": 0.5}


class TestKs:
    def test_is_zero_for_the_same_sample(self) -> None:
        values = pd.Series([1.0, 2.0, 3.0])

        assert ks(values, values) == 0.0

    def test_is_one_for_samples_that_do_not_overlap(self) -> None:
        assert ks(pd.Series([1.0, 2.0]), pd.Series([10.0, 20.0])) == 1.0

    def test_known_value(self) -> None:
        assert ks(pd.Series([1, 2, 3, 4]), pd.Series([3, 4, 5, 6])) == pytest.approx(0.5)

    def test_drops_nulls(self) -> None:
        assert ks(pd.Series([1.0, None, 2.0]), pd.Series([1.0, 2.0])) == 0.0


@pytest.mark.parametrize(
    ("value", "thresholds", "expected"),
    [
        (0.0, PSI_THRESHOLDS, Level.NONE),
        (0.0999, PSI_THRESHOLDS, Level.NONE),
        (0.1, PSI_THRESHOLDS, Level.MODERATE),
        (0.2499, PSI_THRESHOLDS, Level.MODERATE),
        (0.25, PSI_THRESHOLDS, Level.HIGH),
        (9.3, PSI_THRESHOLDS, Level.HIGH),
        (0.1, KS_THRESHOLDS, Level.MODERATE),
        (0.2, KS_THRESHOLDS, Level.HIGH),
    ],
)
def test_level_boundaries(value: float, thresholds: tuple[float, float], expected: Level) -> None:
    assert level(value, thresholds) is expected


@pytest.fixture(scope="module")
def sample() -> pd.DataFrame:
    return clean(read_raw(SAMPLE))


class TestCompare:
    def test_the_same_year_has_no_drift(self, sample: pd.DataFrame) -> None:
        results = compare(sample, sample)

        assert [r.column for r in results] == [*DRIFT_CATEGORIES, *DRIFT_NUMBERS]
        assert all(r.value == pytest.approx(0.0, abs=1e-12) for r in results)
        assert {r.level for r in results} == {Level.NONE}

    def test_a_renamed_category_shows_as_high_drift(self, sample: pd.DataFrame) -> None:
        renamed = sample.assign(causa_acidente="uma causa nova")

        drift = {r.column: r for r in compare(sample, renamed)}

        assert drift["causa_acidente"].level is Level.HIGH
        assert drift["uf"].level is Level.NONE

    def test_a_shifted_number_shows_as_high_drift(self, sample: pd.DataFrame) -> None:
        shifted = sample.assign(km=sample["km"] + 10_000)

        drift = {r.column: r for r in compare(sample, shifted)}

        assert drift["km"].value == 1.0
        assert drift["km"].level is Level.HIGH

    def test_as_frame_puts_the_largest_drift_first(self, sample: pd.DataFrame) -> None:
        renamed = sample.assign(causa_acidente="uma causa nova", km=sample["km"] + 10_000)

        table = as_frame(compare(sample, renamed))

        assert list(table.columns) == ["column", "method", "value", "level"]
        assert table.index.tolist() == list(range(len(table)))
        assert table.iloc[0]["level"] == "high"
        assert set(table["level"]) == {"none", "high"}
        assert table.iloc[0]["column"] == "causa_acidente"
        assert table[table["method"] == "ks"].iloc[0]["column"] == "km"
