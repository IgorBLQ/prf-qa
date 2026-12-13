from pathlib import Path

import pandas as pd
import pandera.errors as pe
import pytest

from prf_qa.clean import clean, normalize_text, parse_decimal_comma, parse_id, parse_timestamp
from prf_qa.ingest import read_raw
from prf_qa.schema import CLEAN_SCHEMA, MISSING_MARKERS, NULLABLE_TEXT_COLUMNS

SAMPLE = Path(__file__).parent / "fixtures" / "sample_2019.csv"


def text(*values: str | None) -> pd.Series:
    return pd.Series(values, dtype=str)


@pytest.fixture(scope="module")
def raw() -> pd.DataFrame:
    return read_raw(SAMPLE)


@pytest.fixture
def cleaned(raw: pd.DataFrame) -> pd.DataFrame:
    # Function scope, so mutation testing sees every test that relies on clean().
    return clean(raw)


class TestParseId:
    def test_plain_ids(self) -> None:
        assert parse_id(text("182256", "7")).tolist() == [182256, 7]

    def test_round_ids_in_scientific_notation(self) -> None:
        assert parse_id(text("1e+05", "2e+05", "8e+05")).tolist() == [100000, 200000, 800000]

    def test_result_is_int64(self) -> None:
        assert parse_id(text("1")).dtype == "int64"

    def test_rejects_a_fraction(self) -> None:
        with pytest.raises(ValueError, match=r"^an id is not a whole number$"):
            parse_id(text("1.5"))

    def test_rejects_text(self) -> None:
        with pytest.raises(ValueError, match="Unable to parse"):
            parse_id(text("abc"))


class TestParseDecimalComma:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [("136,9", 136.9), ("225", 225.0), ("-4,766018", -4.766018), ("0", 0.0)],
    )
    def test_values(self, value: str, expected: float) -> None:
        assert parse_decimal_comma(text(value)).tolist() == [expected]

    def test_result_is_float64(self) -> None:
        assert parse_decimal_comma(text("1,5")).dtype == "float64"


class TestParseTimestamp:
    def test_joins_date_and_time(self) -> None:
        result = parse_timestamp(text("2019-01-01"), text("04:00:00"))

        assert result.tolist() == [pd.Timestamp("2019-01-01 04:00:00")]
        assert result.dtype == "datetime64[us]"

    @pytest.mark.parametrize(
        ("date", "time"), [("2019-02-30", "04:00:00"), ("2019-01-01", "25:00:00")]
    )
    def test_rejects_impossible_dates_and_times(self, date: str, time: str) -> None:
        with pytest.raises(ValueError, match=r"doesn't match format|out of range|unconverted"):
            parse_timestamp(text(date), text(time))


class TestNormalizeText:
    def test_trims_and_collapses_blanks(self) -> None:
        assert normalize_text(text("  SAO  JOSE ", "RUSSAS")).tolist() == ["SAO JOSE", "RUSSAS"]

    @pytest.mark.parametrize("marker", ["NA", "N/A", " NA ", "", "   "])
    def test_missing_markers_become_null(self, marker: str) -> None:
        assert normalize_text(text(marker)).isna().all()

    def test_keeps_real_nulls(self) -> None:
        assert normalize_text(text(None)).isna().all()

    def test_lowercase_keeps_accents(self) -> None:
        result = normalize_text(text("Transitar no Acostamento", "Céu Claro"), lowercase=True)

        assert result.tolist() == ["transitar no acostamento", "céu claro"]

    def test_text_like_na_inside_a_value_is_kept(self) -> None:
        assert normalize_text(text("NA PISTA")).tolist() == ["NA PISTA"]


class TestClean:
    def test_meets_the_clean_contract(self, cleaned: pd.DataFrame) -> None:
        CLEAN_SCHEMA.validate(cleaned)

    def test_keeps_every_row(self, raw: pd.DataFrame, cleaned: pd.DataFrame) -> None:
        assert len(cleaned) == len(raw)

    def test_replaces_date_and_time_with_one_timestamp(self, cleaned: pd.DataFrame) -> None:
        assert "data_hora" in cleaned.columns
        assert {"data_inversa", "horario"}.isdisjoint(cleaned.columns)
        assert (cleaned["data_hora"].dt.year == 2019).all()

    def test_converts_the_scientific_id(self, raw: pd.DataFrame, cleaned: pd.DataFrame) -> None:
        position = raw.index[raw["id"] == "2e+05"][0]

        assert cleaned.loc[position, "id"] == 200000

    def test_turns_markers_into_nulls(self, raw: pd.DataFrame, cleaned: pd.DataFrame) -> None:
        had_marker = raw[list(NULLABLE_TEXT_COLUMNS)].isin(MISSING_MARKERS)

        assert had_marker.any(axis=None)
        assert cleaned[list(NULLABLE_TEXT_COLUMNS)][had_marker].notna().sum().sum() == 0

    def test_uso_solo_becomes_a_flag(self, raw: pd.DataFrame, cleaned: pd.DataFrame) -> None:
        assert cleaned["uso_solo"].tolist() == (raw["uso_solo"] == "Sim").tolist()

    def test_known_row(self, raw: pd.DataFrame, cleaned: pd.DataFrame) -> None:
        position = raw.index[raw["km"].str.contains(",")][0]
        expected_km = float(raw.loc[position, "km"].replace(",", "."))

        assert cleaned.loc[position, "km"] == expected_km
        assert cleaned.loc[position, "dia_semana"] == raw.loc[position, "dia_semana"].lower()

    def test_rejects_a_frame_that_breaks_the_clean_contract(self, raw: pd.DataFrame) -> None:
        broken = raw.copy()
        broken.loc[0, "uf"] = "XX"

        with pytest.raises(pe.SchemaErrors):
            clean(broken)


class TestCleanSchema:
    @pytest.mark.parametrize(
        ("column", "value"),
        [
            ("causa_acidente", "Chuva"),
            ("km", -1.0),
            ("mortos", -1),
            ("uf", "XX"),
            ("municipio", None),
        ],
    )
    def test_rejects_a_value_the_cleaning_must_never_produce(
        self, cleaned: pd.DataFrame, column: str, value: str | float | None
    ) -> None:
        broken = cleaned.copy()
        broken[column] = broken[column].astype(object)
        broken.loc[broken.index[0], column] = value
        broken[column] = broken[column].astype(cleaned[column].dtype)

        with pytest.raises(pe.SchemaErrors):
            CLEAN_SCHEMA.validate(broken, lazy=True)

    def test_accepts_nulls_only_where_markers_were_allowed(self, cleaned: pd.DataFrame) -> None:
        broken = cleaned.copy()
        broken.loc[broken.index[0], "uop"] = None

        CLEAN_SCHEMA.validate(broken)
