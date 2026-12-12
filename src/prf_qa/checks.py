"""Data quality rules for a cleaned yearly frame.

The contracts say whether a file can be read; these rules say whether its values make sense.
Each rule finds the offending rows and keeps them, so a report can show what is wrong and where.
A failed rule does not stop the pipeline: the PRF data has known problems, and the point is to
measure them.
"""

from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd

# Brazil, islands included, with a small margin: latitude 33.75 S to 5.27 N, longitude
# 73.99 W to 28.85 W (Ilha da Trindade).
LATITUDE_RANGE = (-34.0, 5.5)
LONGITUDE_RANGE = (-74.5, -28.5)

#: A km marker above this is longer than any federal highway.
MAX_KM = 5000.0

#: Day names as the PRF writes them, in pandas' order (Monday is 0).
WEEKDAY_NAMES = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)

#: Two accidents at the same moment and place are probably the same one recorded twice.
SAME_ACCIDENT = ["data_hora", "uf", "br", "km"]

Finder = Callable[[pd.DataFrame, int], pd.Series]


@dataclass(frozen=True)
class Rule:
    name: str
    description: str
    find: Finder


@dataclass(frozen=True)
class RuleResult:
    rule: Rule
    checked: int
    offending: pd.DataFrame

    @property
    def failures(self) -> int:
        return len(self.offending)

    @property
    def passed(self) -> bool:
        return self.failures == 0

    @property
    def share(self) -> float:
        return self.failures / self.checked if self.checked else 0.0


def _missing_values(frame: pd.DataFrame, year: int) -> pd.Series:
    return frame.isna().any(axis=1)


def _possible_duplicates(frame: pd.DataFrame, year: int) -> pd.Series:
    return frame.duplicated(SAME_ACCIDENT, keep=False)


def _outside_brazil(frame: pd.DataFrame, year: int) -> pd.Series:
    inside = frame["latitude"].between(*LATITUDE_RANGE) & frame["longitude"].between(
        *LONGITUDE_RANGE
    )
    return ~inside


def _impossible_km(frame: pd.DataFrame, year: int) -> pd.Series:
    return (frame["km"] < 0) | (frame["km"] > MAX_KM)


def _date_outside_year(frame: pd.DataFrame, year: int) -> pd.Series:
    years = pd.Series(frame["data_hora"].dt.year, index=frame.index)
    return years != year


def _weekday_mismatch(frame: pd.DataFrame, year: int) -> pd.Series:
    days = pd.Series(frame["data_hora"].dt.day_of_week, index=frame.index)
    return frame["dia_semana"] != days.map(dict(enumerate(WEEKDAY_NAMES)))


def _injured_sum(frame: pd.DataFrame, year: int) -> pd.Series:
    return frame["feridos"] != frame["feridos_leves"] + frame["feridos_graves"]


def _people_sum(frame: pd.DataFrame, year: int) -> pd.Series:
    accounted = (
        frame["mortos"]
        + frame["feridos_leves"]
        + frame["feridos_graves"]
        + frame["ilesos"]
        + frame["ignorados"]
    )
    return frame["pessoas"] != accounted


def _class_vs_deaths(frame: pd.DataFrame, year: int) -> pd.Series:
    fatal = frame["classificacao_acidente"] == "com vítimas fatais"
    return fatal.fillna(False) != (frame["mortos"] > 0)


RULES: tuple[Rule, ...] = (
    Rule("missing_values", "A field is empty or was written as NA.", _missing_values),
    Rule(
        "possible_duplicates",
        "Another accident has the same date, time, state, highway and km.",
        _possible_duplicates,
    ),
    Rule("outside_brazil", "The coordinates fall outside Brazil.", _outside_brazil),
    Rule("impossible_km", f"The km marker is negative or above {MAX_KM:,.0f}.", _impossible_km),
    Rule("date_outside_year", "The date is not in the year of the file.", _date_outside_year),
    Rule("weekday_mismatch", "The weekday does not match the date.", _weekday_mismatch),
    Rule("injured_sum", "feridos is not feridos_leves + feridos_graves.", _injured_sum),
    Rule(
        "people_sum",
        "pessoas is not the sum of the dead, injured, unhurt and unknown.",
        _people_sum,
    ),
    Rule(
        "class_vs_deaths",
        "The accident is classed as fatal without deaths, or has deaths without that class.",
        _class_vs_deaths,
    ),
)


def run_checks(frame: pd.DataFrame, year: int, rules: tuple[Rule, ...] = RULES) -> list[RuleResult]:
    """Run every rule on a cleaned frame from the file of ``year``."""
    results = []
    for rule in rules:
        mask = rule.find(frame, year).astype(bool)
        results.append(RuleResult(rule=rule, checked=len(frame), offending=frame[mask]))
    return results


def missing_by_column(frame: pd.DataFrame) -> pd.Series:
    """Count the empty fields of each column that has any."""
    counts = frame.isna().sum()
    return counts[counts > 0].sort_values(ascending=False)
