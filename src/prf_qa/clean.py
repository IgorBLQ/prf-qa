"""Turn a raw yearly file into typed columns ready for analysis.

The input is a frame that meets the raw contract (:data:`prf_qa.schema.RAW_SCHEMA`), with every
column still text. The output meets :data:`prf_qa.schema.CLEAN_SCHEMA`.
"""

import pandas as pd

from prf_qa.schema import (
    CATEGORY_COLUMNS,
    CLEAN_SCHEMA,
    COUNT_COLUMNS,
    DATE_FORMAT,
    MISSING_MARKERS,
    TIME_FORMAT,
)


def parse_id(values: pd.Series) -> pd.Series:
    """Parse ids, including round ones published in scientific notation (``2e+05``)."""
    numbers = pd.to_numeric(values, errors="raise")
    if not (numbers % 1 == 0).all():
        raise ValueError("an id is not a whole number")
    return numbers.astype("int64")


def parse_decimal_comma(values: pd.Series) -> pd.Series:
    """Parse numbers written with a decimal comma (``-4,766018``)."""
    return values.str.replace(",", ".", regex=False).astype("float64")


def parse_timestamp(dates: pd.Series, times: pd.Series) -> pd.Series:
    """Join ``YYYY-MM-DD`` dates and ``HH:MM:SS`` times into one timestamp."""
    return pd.to_datetime(dates + " " + times, format=f"{DATE_FORMAT} {TIME_FORMAT}")


def normalize_text(values: pd.Series, *, lowercase: bool = False) -> pd.Series:
    """Trim and collapse blanks, turn missing-value markers into nulls, optionally lowercase."""
    text = values.str.replace(r"\s+", " ", regex=True).str.strip()
    text = text.mask(text.isin(MISSING_MARKERS) | (text == ""))
    return text.str.lower() if lowercase else text


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    """Return the typed version of a raw yearly frame, checked against the clean contract."""
    columns: dict[str, pd.Series] = {
        "id": parse_id(raw["id"]),
        "data_hora": parse_timestamp(raw["data_inversa"], raw["horario"]),
    }
    for column in raw.columns.drop(["id", "data_inversa", "horario"]):
        values = raw[column]
        if column in CATEGORY_COLUMNS:
            columns[column] = normalize_text(values, lowercase=True)
        elif column in COUNT_COLUMNS or column == "br":
            columns[column] = values.astype("int64")
        elif column in ("km", "latitude", "longitude"):
            columns[column] = parse_decimal_comma(values)
        elif column == "uso_solo":
            columns[column] = values == "Sim"
        else:
            columns[column] = normalize_text(values)

    cleaned: pd.DataFrame = CLEAN_SCHEMA.validate(pd.DataFrame(columns), lazy=True)
    return cleaned
