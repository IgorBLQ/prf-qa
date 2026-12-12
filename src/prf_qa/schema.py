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

# Digits are written as [0-9]: in Python regexes \d also matches digits of other scripts,
# such as the Arabic-Indic zero (U+0660).
# Numbers have a bounded number of digits, well above any real value, so they fit in int64.
# An id is a positive whole number without leading zeros (up to 7 digits so far); a few round
# ids (100000, 200000, ...) are published as "1e+05".
ID_PATTERN = r"[1-9][0-9]{0,11}|[1-9]e\+(0[0-9]|1[01])"
ROAD_NUMBER = r"[0-9]{1,4}"
COUNT = r"[0-9]{1,6}"
KM = r"[0-9]{1,5}(,[0-9]+)?"
# A few 2017 coordinates lost their decimal comma (-1033382874); the quality checks flag them.
COORDINATE = r"-?[0-9]{1,12}(,[0-9]+)?"
DATE_FORMAT = "%Y-%m-%d"
TIME_FORMAT = "%H:%M:%S"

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


def _exists_as(fmt: str, name: str) -> pa.Check:
    """Check that each value is a real date or time in ``fmt`` (``2019-02-30`` is not)."""

    def exists(values: pd.Series) -> pd.Series:
        return pd.Series(pd.to_datetime(values, format=fmt, errors="coerce")).notna()

    return pa.Check(exists, name=name)


#: Ids must be unique as numbers: "1" and "1e+00" are the same id written twice.
def _unique_as_number(values: pd.Series) -> pd.Series:
    return ~pd.Series(pd.to_numeric(values, errors="coerce")).duplicated(keep=False)


UNIQUE_AS_NUMBER = pa.Check(_unique_as_number, name="unique_as_number")

#: A required text field must say something: not blank and not a missing-value marker.
FILLED = pa.Check(
    lambda values: values.str.strip().ne("") & ~values.str.strip().isin(MISSING_MARKERS),
    name="filled",
)


def _text(*checks: pa.Check, nullable: bool = False) -> pa.Column:
    return pa.Column(str, checks=list(checks), nullable=nullable)


def _one_of(values: tuple[str, ...]) -> pa.Column:
    return _text(pa.Check.isin(values))


def _matches(pattern: str) -> pa.Column:
    return _text(_fullmatch(pattern))


RAW_SCHEMA = pa.DataFrameSchema(
    {
        "id": _text(_fullmatch(ID_PATTERN), UNIQUE_AS_NUMBER),
        "data_inversa": _text(
            _fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}"), _exists_as(DATE_FORMAT, "real_date")
        ),
        "dia_semana": _one_of(WEEKDAYS),
        "horario": _text(
            _fullmatch(r"[0-9]{2}:[0-9]{2}:[0-9]{2}"), _exists_as(TIME_FORMAT, "real_time")
        ),
        "uf": _one_of(UFS),
        "br": _matches(ROAD_NUMBER),
        "km": _matches(KM),
        "municipio": _text(FILLED),
        "causa_acidente": _text(FILLED),
        "tipo_acidente": _text(nullable=True),
        "classificacao_acidente": _one_of(ACCIDENT_CLASSES + MISSING_MARKERS),
        "fase_dia": _one_of(DAY_PHASES),
        "sentido_via": _one_of(DIRECTIONS),
        "condicao_metereologica": _one_of(WEATHER),
        "tipo_pista": _one_of(ROAD_TYPES),
        "tracado_via": _text(FILLED),
        "uso_solo": _one_of(URBAN),
        **{column: _matches(COUNT) for column in COUNT_COLUMNS},
        "latitude": _matches(COORDINATE),
        "longitude": _matches(COORDINATE),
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
        "data_hora": pa.Column("datetime64[us]"),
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
