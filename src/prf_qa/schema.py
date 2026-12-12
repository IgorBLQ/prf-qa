"""Data contracts for the PRF accident files.

``RAW_SCHEMA`` describes a yearly file exactly as the PRF publishes it, with every column still
text (see :func:`prf_qa.ingest.read_raw`). It covers the layout used since 2017: 30 columns, with
coordinates and the police unit of each accident. Files from 2007 to 2016 use older layouts and
are out of scope.

The contract states what the rest of the pipeline can rely on: which columns exist, in which
order, which ones are always filled and the format of each value. Odd values that the PRF does
publish, such as ``NA`` written as text or an id in scientific notation, are allowed here on
purpose and reported by the quality checks instead, so a real file only breaks the contract when
its format really changes.

``CLEAN_SCHEMA`` describes the frame the cleaning step returns: typed columns, a single
``data_hora`` timestamp, categories in lowercase and missing-value markers turned into nulls.
"""

import pandas as pd
import pandera.pandas as pa

FIRST_YEAR = 2017

#: Text the PRF writes in some fields instead of leaving them empty.
MISSING_MARKERS = ("NA", "N/A")

UFS = (
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA",
    "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO",
)  # fmt: skip

WEEKDAYS = (
    "domingo",
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
)

ACCIDENT_CLASSES = ("Sem Vítimas", "Com Vítimas Feridas", "Com Vítimas Fatais")
DAY_PHASES = ("Amanhecer", "Pleno dia", "Anoitecer", "Plena Noite")
DIRECTIONS = ("Crescente", "Decrescente", "Não Informado")
WEATHER = (
    "Céu Claro", "Sol", "Nublado", "Chuva", "Garoa/Chuvisco", "Nevoeiro/Neblina",
    "Vento", "Granizo", "Neve", "Ignorado",
)  # fmt: skip
ROAD_TYPES = ("Simples", "Dupla", "Múltipla")
URBAN = ("Sim", "Não")

# An id is a whole number; a few round ids (100000, 200000, ...) are published as "1e+05".
ID_PATTERN = r"\d+|\de\+\d{2}"
WHOLE_NUMBER = r"\d+"
DECIMAL_COMMA = r"-?\d+(,\d+)?"

COUNT_COLUMNS = (
    "pessoas",
    "mortos",
    "feridos_leves",
    "feridos_graves",
    "ilesos",
    "ignorados",
    "feridos",
    "veiculos",
)


def _fullmatch(pattern: str) -> pa.Check:
    """Check that the whole value matches ``pattern`` (``str_matches`` only anchors the start)."""
    return pa.Check.str_matches(rf"(?:{pattern})\Z")


def _text(*checks: pa.Check, nullable: bool = False) -> pa.Column:
    return pa.Column(str, checks=list(checks), nullable=nullable)


def _one_of(values: tuple[str, ...]) -> pa.Column:
    return _text(pa.Check.isin(values))


def _matches(pattern: str) -> pa.Column:
    return _text(_fullmatch(pattern))


RAW_SCHEMA = pa.DataFrameSchema(
    {
        "id": pa.Column(str, checks=_fullmatch(ID_PATTERN), unique=True),
        "data_inversa": _matches(r"\d{4}-\d{2}-\d{2}"),
        "dia_semana": _one_of(WEEKDAYS),
        "horario": _matches(r"\d{2}:\d{2}:\d{2}"),
        "uf": _one_of(UFS),
        "br": _matches(WHOLE_NUMBER),
        "km": _matches(DECIMAL_COMMA),
        "municipio": _text(),
        "causa_acidente": _text(),
        "tipo_acidente": _text(nullable=True),
        "classificacao_acidente": _one_of(ACCIDENT_CLASSES + MISSING_MARKERS),
        "fase_dia": _one_of(DAY_PHASES),
        "sentido_via": _one_of(DIRECTIONS),
        "condicao_metereologica": _one_of(WEATHER),
        "tipo_pista": _one_of(ROAD_TYPES),
        "tracado_via": _text(),
        "uso_solo": _one_of(URBAN),
        **{column: _matches(WHOLE_NUMBER) for column in COUNT_COLUMNS},
        "latitude": _matches(DECIMAL_COMMA),
        "longitude": _matches(DECIMAL_COMMA),
        "regional": _text(),
        "delegacia": _text(),
        "uop": _text(),
    },
    strict=True,
    ordered=True,
    name="PRF accident file (2017 layout)",
)


def validate_raw(frame: pd.DataFrame) -> pd.DataFrame:
    """Check ``frame`` against the raw contract and return it unchanged.

    Every problem is collected before failing, so one run shows all of them. Raises
    :class:`pandera.errors.SchemaErrors` when the frame breaks the contract.
    """
    validated: pd.DataFrame = RAW_SCHEMA.validate(frame, lazy=True)
    return validated


#: Text columns whose values are categories; the cleaning step writes them in lowercase.
CATEGORY_COLUMNS = (
    "dia_semana",
    "causa_acidente",
    "tipo_acidente",
    "classificacao_acidente",
    "fase_dia",
    "sentido_via",
    "condicao_metereologica",
    "tipo_pista",
    "tracado_via",
)

#: Columns where the PRF may write a missing-value marker instead of a value.
NULLABLE_TEXT_COLUMNS = ("tipo_acidente", "classificacao_acidente", "regional", "delegacia", "uop")


LOWERCASE = pa.Check(lambda values: values == values.str.lower(), name="lowercase")


def _category(*, nullable: bool = False) -> pa.Column:
    return pa.Column(str, checks=LOWERCASE, nullable=nullable)


CLEAN_SCHEMA = pa.DataFrameSchema(
    {
        "id": pa.Column("int64", checks=pa.Check.gt(0), unique=True),
        "data_hora": pa.Column("datetime64[ns]"),
        "dia_semana": _category(),
        "uf": pa.Column(str, checks=pa.Check.isin(UFS)),
        "br": pa.Column("int64", checks=pa.Check.ge(0)),
        "km": pa.Column("float64", checks=pa.Check.ge(0)),
        "municipio": pa.Column(str),
        "causa_acidente": _category(),
        "tipo_acidente": _category(nullable=True),
        "classificacao_acidente": _category(nullable=True),
        "fase_dia": _category(),
        "sentido_via": _category(),
        "condicao_metereologica": _category(),
        "tipo_pista": _category(),
        "tracado_via": _category(),
        "uso_solo": pa.Column(bool),
        **{column: pa.Column("int64", checks=pa.Check.ge(0)) for column in COUNT_COLUMNS},
        "latitude": pa.Column("float64"),
        "longitude": pa.Column("float64"),
        "regional": pa.Column(str, nullable=True),
        "delegacia": pa.Column(str, nullable=True),
        "uop": pa.Column(str, nullable=True),
    },
    strict=True,
    ordered=True,
    name="PRF accidents, cleaned",
)
