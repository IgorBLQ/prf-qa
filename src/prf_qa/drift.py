"""Measure how the accident data drifts from one year to another.

Categorical columns are compared with the Population Stability Index (PSI) and numeric columns
with the two-sample Kolmogorov-Smirnov (KS) statistic. Each yearly file has tens of thousands of
rows, so a KS p-value is tiny for any difference at all; the level of drift is read from the
size of the statistic instead.
"""

import math
from dataclasses import dataclass
from enum import StrEnum

import pandas as pd
from scipy import stats

from prf_qa.schema import CATEGORY_COLUMNS

#: Category share used in place of zero, so a category missing from one year has a finite PSI.
EPSILON = 1e-4

#: Usual PSI reading: below 0.1 the population is stable, from 0.25 on it has changed a lot.
PSI_THRESHOLDS = (0.1, 0.25)

#: KS statistic levels: the largest gap between the two cumulative distributions.
KS_THRESHOLDS = (0.1, 0.2)

MISSING = "<missing>"

DRIFT_CATEGORIES = ("uf", *CATEGORY_COLUMNS, "uso_solo")
DRIFT_NUMBERS = (
    "hora",
    "km",
    "latitude",
    "longitude",
    "pessoas",
    "mortos",
    "feridos",
    "veiculos",
)


class Level(StrEnum):
    NONE = "none"
    MODERATE = "moderate"
    HIGH = "high"


def level(value: float, thresholds: tuple[float, float]) -> Level:
    """Classify a drift measure as none, moderate or high."""
    moderate, high = thresholds
    if value >= high:
        return Level.HIGH
    if value >= moderate:
        return Level.MODERATE
    return Level.NONE


def shares(values: pd.Series) -> pd.Series:
    """Share of each category, with missing values counted as a category of their own."""
    return values.astype(object).fillna(MISSING).astype(str).value_counts(normalize=True)


def psi(before: pd.Series, after: pd.Series, epsilon: float = EPSILON) -> float:
    """Population Stability Index between two samples of a categorical column.

    ``sum((after - before) * ln(after / before))`` over the shares of every category seen in
    either sample. Shares below ``epsilon`` are raised to it. The index is zero for identical
    distributions, never negative and symmetric in its two arguments.
    """
    expected, actual = shares(before).align(shares(after), fill_value=0.0)
    expected = expected.clip(lower=epsilon)
    actual = actual.clip(lower=epsilon)
    return float(sum((a - e) * math.log(a / e) for e, a in zip(expected, actual, strict=True)))


def ks(before: pd.Series, after: pd.Series) -> float:
    """Kolmogorov-Smirnov statistic between two samples of a numeric column, nulls dropped."""
    result = stats.ks_2samp(before.dropna().to_numpy(), after.dropna().to_numpy())
    return float(result.statistic)


@dataclass(frozen=True)
class ColumnDrift:
    column: str
    method: str
    value: float
    level: Level


def with_hour(frame: pd.DataFrame) -> pd.DataFrame:
    """Add the hour of day, a number that can drift even when the dates cannot be compared."""
    return frame.assign(hora=frame["data_hora"].dt.hour)


def compare(before: pd.DataFrame, after: pd.DataFrame) -> list[ColumnDrift]:
    """Measure the drift of every tracked column between two cleaned yearly frames."""
    before, after = with_hour(before), with_hour(after)
    results = []
    for column in DRIFT_CATEGORIES:
        value = psi(before[column], after[column])
        results.append(ColumnDrift(column, "psi", value, level(value, PSI_THRESHOLDS)))
    for column in DRIFT_NUMBERS:
        value = ks(before[column], after[column])
        results.append(ColumnDrift(column, "ks", value, level(value, KS_THRESHOLDS)))
    return results


def as_frame(results: list[ColumnDrift]) -> pd.DataFrame:
    """Drift results as a table, largest drift of each method first."""
    table = pd.DataFrame(
        [(r.column, r.method, r.value, str(r.level)) for r in results],
        columns=["column", "method", "value", "level"],
    )
    return table.sort_values(["method", "value"], ascending=[False, False], ignore_index=True)
