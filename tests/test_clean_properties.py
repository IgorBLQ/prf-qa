"""Property-based tests: hypothesis looks for inputs that break the cleaning step."""

import pandas as pd
from hypothesis import given
from hypothesis import strategies as st
from strategies import LATIN_1_TEXT, raw_frames

from prf_qa.clean import clean, normalize_text, parse_decimal_comma
from prf_qa.schema import CLEAN_SCHEMA, validate_raw


@given(raw_frames())
def test_the_generator_only_builds_frames_the_raw_contract_accepts(raw: pd.DataFrame) -> None:
    validate_raw(raw)


@given(raw_frames())
def test_any_frame_the_raw_contract_accepts_cleans_into_a_valid_frame(raw: pd.DataFrame) -> None:
    cleaned = clean(raw)

    CLEAN_SCHEMA.validate(cleaned)
    assert len(cleaned) == len(raw)


@given(
    st.decimals(min_value=-90, max_value=90, places=8, allow_nan=False, allow_infinity=False).map(
        lambda value: format(value, "f")
    )
)
def test_a_coordinate_printed_back_with_a_comma_reads_the_same(written: str) -> None:
    with_comma = written.replace(".", ",")

    parsed = parse_decimal_comma(pd.Series([with_comma], dtype=str))[0]

    assert parsed == float(written)


@given(st.lists(st.none() | LATIN_1_TEXT, max_size=10), st.booleans())
def test_normalizing_text_twice_equals_normalizing_once(
    values: list[str | None], lowercase: bool
) -> None:
    once = normalize_text(pd.Series(values, dtype=str), lowercase=lowercase)
    twice = normalize_text(once, lowercase=lowercase)

    pd.testing.assert_series_equal(twice, once)
