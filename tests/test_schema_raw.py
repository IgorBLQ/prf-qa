import pandas as pd
import pandera.errors as pe
import pytest

from prf_qa.schema import RAW_SCHEMA, validate_raw

# Two rows copied from the real 2019 and 2025 files, as read_raw() returns them.
VALID_ROWS = [
    {
        "id": "182256", "data_inversa": "2019-01-01", "dia_semana": "terça-feira",
        "horario": "04:00:00", "uf": "CE", "br": "116", "km": "136,9", "municipio": "RUSSAS",
        "causa_acidente": "Animais na Pista", "tipo_acidente": "Atropelamento de Animal",
        "classificacao_acidente": "Sem Vítimas", "fase_dia": "Amanhecer",
        "sentido_via": "Decrescente", "condicao_metereologica": "Vento", "tipo_pista": "Simples",
        "tracado_via": "Curva", "uso_solo": "Não", "pessoas": "1", "mortos": "0",
        "feridos_leves": "0", "feridos_graves": "0", "ilesos": "1", "ignorados": "0",
        "feridos": "0", "veiculos": "1", "latitude": "-4,766018", "longitude": "-38,056034",
        "regional": "SPRF-CE", "delegacia": "DEL03-CE", "uop": "UOP01-DEL03-CE",
    },
    {
        "id": "652493", "data_inversa": "2025-01-01", "dia_semana": "quarta-feira",
        "horario": "06:20:00", "uf": "SP", "br": "116", "km": "225", "municipio": "GUARULHOS",
        "causa_acidente": "Reação tardia ou ineficiente do condutor",
        "tipo_acidente": "Tombamento", "classificacao_acidente": "Com Vítimas Feridas",
        "fase_dia": "Pleno dia", "sentido_via": "Decrescente",
        "condicao_metereologica": "Céu Claro", "tipo_pista": "Múltipla",
        "tracado_via": "Reta;Declive", "uso_solo": "Sim", "pessoas": "2", "mortos": "0",
        "feridos_leves": "1", "feridos_graves": "0", "ilesos": "0", "ignorados": "1",
        "feridos": "1", "veiculos": "2", "latitude": "-23,48586772",
        "longitude": "-46,54075317", "regional": "SPRF-SP", "delegacia": "DEL01-SP",
        "uop": "UOP01-DEL01-SP",
    },
]  # fmt: skip


@pytest.fixture
def valid() -> pd.DataFrame:
    return pd.DataFrame(VALID_ROWS, dtype=str)


def failures(frame: pd.DataFrame) -> pd.DataFrame:
    with pytest.raises(pe.SchemaErrors) as error:
        validate_raw(frame)
    cases: pd.DataFrame = error.value.failure_cases
    return cases


def test_the_contract_lists_the_30_columns_of_the_2017_layout() -> None:
    assert list(RAW_SCHEMA.columns) == list(VALID_ROWS[0])
    assert len(RAW_SCHEMA.columns) == 30


def test_accepts_rows_as_published(valid: pd.DataFrame) -> None:
    pd.testing.assert_frame_equal(validate_raw(valid), valid)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("id", "1e+05"),
        ("classificacao_acidente", "NA"),
        ("regional", "N/A"),
        ("tipo_acidente", None),
        ("latitude", "4"),
        ("km", "0"),
        ("longitude", "-4016764289"),
    ],
)
def test_accepts_known_quirks_of_the_published_files(
    valid: pd.DataFrame, column: str, value: str | None
) -> None:
    valid.loc[0, column] = value

    validate_raw(valid)


def test_a_missing_column_is_named_in_the_error(valid: pd.DataFrame) -> None:
    cases = failures(valid.drop(columns="km"))

    assert "km" in cases["failure_case"].tolist()
    assert "column_in_dataframe" in cases["check"].tolist()


def test_a_renamed_column_is_reported(valid: pd.DataFrame) -> None:
    cases = failures(valid.rename(columns={"condicao_metereologica": "condicao_meteorologica"}))

    assert {"condicao_metereologica", "condicao_meteorologica"} <= set(cases["failure_case"])


def test_rejects_an_extra_column(valid: pd.DataFrame) -> None:
    cases = failures(valid.assign(ano="2019"))

    assert "ano" in cases["failure_case"].tolist()


def test_rejects_columns_out_of_order(valid: pd.DataFrame) -> None:
    columns = list(valid.columns)
    columns[0], columns[1] = columns[1], columns[0]

    failures(valid[columns])


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("id", "abc"),
        ("id", "182257.0"),
        ("data_inversa", "01/01/2019"),
        ("dia_semana", "Domingo"),
        ("horario", "4:00"),
        ("uf", "XX"),
        ("br", "BR-116"),
        ("km", "136.9"),
        ("km", "136,9 "),
        ("municipio", None),
        ("classificacao_acidente", "Com Vitimas Fatais"),
        ("uso_solo", "Rural"),
        ("mortos", "-1"),
        ("veiculos", "1,0"),
        ("latitude", "-4.766018"),
        ("longitude", None),
        ("uop", None),
        # Found by the property-based tests of the cleaning step:
        ("id", "0"),
        ("id", "007"),
        ("id", "\u0660"),
        ("id", "1234567890123"),
        ("data_inversa", "2019-02-30"),
        ("data_inversa", "0000-00-00"),
        ("horario", "25:00:00"),
        ("municipio", "  "),
        ("causa_acidente", "NA"),
        ("tracado_via", ""),
        ("br", "12345"),
        ("km", "-1"),
        ("feridos", "1234567"),
        ("latitude", "-1234567890123,5"),
    ],
)
def test_rejects_a_value_out_of_format(valid: pd.DataFrame, column: str, value: str | None) -> None:
    valid.loc[1, column] = value

    cases = failures(valid)

    assert set(cases["column"]) == {column}
    assert set(cases["index"]) == {1}


def test_rejects_a_repeated_id(valid: pd.DataFrame) -> None:
    valid.loc[1, "id"] = VALID_ROWS[0]["id"]

    cases = failures(valid)

    assert set(cases["column"]) == {"id"}


def test_rejects_the_same_id_written_two_ways(valid: pd.DataFrame) -> None:
    valid.loc[0, "id"] = "200000"
    valid.loc[1, "id"] = "2e+05"

    cases = failures(valid)

    assert set(cases["check"]) == {"unique_as_number"}


def test_reports_every_problem_at_once(valid: pd.DataFrame) -> None:
    valid.loc[0, "uf"] = "XX"
    valid.loc[1, "km"] = "136.9"

    cases = failures(valid)

    assert set(cases["column"]) == {"uf", "km"}
