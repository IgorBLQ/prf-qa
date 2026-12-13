"""Find the moments where a series of the accident data changes, with ADWIN.

ADWIN (adaptive windowing, Bifet and Gavalda 2007) keeps a window of the latest values and drops
its older part whenever the two parts have means that differ more than chance allows, with a
confidence set by ``delta``. Each drop is a change point.

The series are daily: a monthly series of ten years has only 118 values, too few for ADWIN to
tell a change from noise, and a stream of single accidents follows the hour of the day.
"""

import itertools
from dataclasses import dataclass

import pandas as pd
from river.drift import ADWIN

#: ADWIN's default confidence: a false alarm on a stable series about once in 500 tests.
DELTA = 0.002

FATAL_CLASS = "com vítimas fatais"


@dataclass(frozen=True)
class Change:
    """A change point: the day ADWIN saw it and the mean of the series before and after."""

    series: str
    at: pd.Timestamp
    mean_before: float
    mean_after: float


def detect(series: pd.Series, delta: float = DELTA) -> list[Change]:
    """Feed a time-indexed series to ADWIN, in time order, and return where it changed.

    The detections split the series into stretches. ``mean_before`` is the mean of the stretch
    that ends at a change, and ``mean_after`` the mean of the one that starts there. ADWIN's own
    window is not used for this: at the moment of a change it still holds part of the old level.
    Nulls are skipped.
    """
    values = series.dropna().sort_index()
    detector = ADWIN(delta=delta, clock=1)
    cuts = []
    for position, value in enumerate(values.to_numpy(dtype=float)):
        detector.update(value)
        if detector.drift_detected:
            cuts.append(position)
    bounds = [0, *cuts, len(values)]
    means = [float(values.iloc[a:b].mean()) for a, b in itertools.pairwise(bounds)]
    return [
        Change(str(series.name), pd.Timestamp(values.index[cut]), means[i], means[i + 1])
        for i, cut in enumerate(cuts)
    ]


def daily_series(frame: pd.DataFrame) -> pd.DataFrame:
    """Daily accidents, deaths and share of fatal accidents of one or more cleaned frames."""
    days = frame.set_index("data_hora").resample("D")
    accidents = days.size()
    fatal = days["classificacao_acidente"].apply(lambda values: (values == FATAL_CLASS).sum())
    return pd.DataFrame(
        {
            "accidents": accidents,
            "deaths": days["mortos"].sum(),
            "fatal_share": fatal / accidents.where(accidents > 0),
        }
    )


def detect_all(frame: pd.DataFrame, delta: float = DELTA) -> list[Change]:
    """Change points of every daily series of a cleaned frame, in time order."""
    series = daily_series(frame)
    changes = [change for column in series for change in detect(series[column], delta)]
    return sorted(changes, key=lambda change: (change.at, change.series))


def as_frame(changes: list[Change]) -> pd.DataFrame:
    """Change points as a table."""
    return pd.DataFrame(
        [(c.series, c.at, c.mean_before, c.mean_after) for c in changes],
        columns=["series", "at", "mean_before", "mean_after"],
    )
