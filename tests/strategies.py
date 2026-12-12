"""Hypothesis strategies that build raw frames from the raw contract itself.

Each column is generated from the same patterns and allowed values that RAW_SCHEMA checks, so a
generated frame is any frame the contract accepts, not only frames that look like real data.
"""

from typing import Any, Literal

import pandas as pd
from hypothesis import strategies as st

from prf_qa import schema

# Text as the PRF could write it in latin-1, without control characters.
CONTROL_CHARACTERS: list[Literal["Cc"]] = ["Cc"]
LATIN_1_TEXT = st.text(
    alphabet=st.characters(codec="latin-1", exclude_categories=CONTROL_CHARACTERS),
    max_size=30,
)


def _pattern(pattern: str) -> st.SearchStrategy[str]:
    return st.from_regex(rf"(?:{pattern})\Z", fullmatch=True)


#: Columns with a check beyond their pattern: the date and time must exist.
REAL_VALUES: dict[str, st.SearchStrategy[str]] = {
    "data_inversa": st.dates().map(lambda day: day.isoformat()),
    "horario": st.times().map(lambda moment: moment.isoformat(timespec="seconds")),
}


def _column(name: str) -> st.SearchStrategy[Any]:
    """Draw one value for ``name`` from what the raw contract accepts in that column."""
    if name in REAL_VALUES:
        return REAL_VALUES[name]
    column = schema.RAW_SCHEMA.columns[name]
    for check in column.checks:
        statistics = check.statistics
        if "allowed_values" in statistics:
            return st.sampled_from(sorted(statistics["allowed_values"]))
        if "pattern" in statistics:
            # The contract wraps every pattern as "(?:pattern)\Z"; generate from the inner one.
            return _pattern(statistics["pattern"].removeprefix("(?:").removesuffix(")\\Z"))
    if any(check.name == "filled" for check in column.checks):
        return LATIN_1_TEXT.filter(_filled)
    if column.nullable:
        return st.none() | LATIN_1_TEXT
    return LATIN_1_TEXT


def _filled(value: str) -> bool:
    return value.strip() != "" and value.strip() not in schema.MISSING_MARKERS


@st.composite
def raw_frames(draw: st.DrawFn, max_rows: int = 5) -> pd.DataFrame:
    """Draw a frame the raw contract accepts: every column as text, ids unique by value."""
    size = draw(st.integers(min_value=0, max_value=max_rows))
    # "1" and "1e+00" are the same id, so uniqueness is by value, as in the contract.
    ids = draw(st.lists(_column("id"), min_size=size, max_size=size, unique_by=lambda v: float(v)))
    rows = [
        {name: draw(_column(name)) for name in schema.RAW_SCHEMA.columns} | {"id": row_id}
        for row_id in ids
    ]
    return pd.DataFrame(rows, columns=list(schema.RAW_SCHEMA.columns), dtype=str)
