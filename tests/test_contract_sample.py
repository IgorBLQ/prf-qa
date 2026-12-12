"""Contract tests on a sample of real rows, read through the real reader.

The positive test proves that the contract accepts the data as the PRF publishes it. The
negative tests break a copy of the sample the way a real file could change (a renamed column,
another separator, another encoding, a new value) and check that the contract notices.
"""

from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pandera.errors as pe
import pytest

from prf_qa.ingest import read_raw
from prf_qa.schema import UFS, validate_raw

SAMPLE = Path(__file__).parent / "fixtures" / "sample_2019.csv"


@pytest.fixture(scope="module")
def sample() -> pd.DataFrame:
    return read_raw(SAMPLE)


def test_the_real_sample_meets_the_contract(sample: pd.DataFrame) -> None:
    validate_raw(sample)


def test_the_sample_has_the_cases_the_contract_must_accept(sample: pd.DataFrame) -> None:
    assert len(sample) == 300
    assert set(sample["uf"]) == set(UFS)
    assert sample["id"].str.contains("e+", regex=False).any()
    assert sample.isin(["NA", "N/A"]).any(axis=None)
    assert sample["tipo_acidente"].isna().any()
    assert sample["tracado_via"].str.contains(";", regex=False).any()


def test_the_sample_keeps_the_published_bytes() -> None:
    content = SAMPLE.read_bytes()

    assert content.count(b"\r\n") == 301
    assert "terça-feira".encode("latin-1") in content


def replace_in_header(old: bytes, new: bytes) -> Callable[[bytes], bytes]:
    def change(content: bytes) -> bytes:
        header, rest = content.split(b"\r\n", 1)
        return header.replace(old, new) + b"\r\n" + rest

    return change


def reencode_as_utf8(content: bytes) -> bytes:
    return content.decode("latin-1").encode("utf-8")


def comma_separated(content: bytes) -> bytes:
    return content.replace(b";", b",")


def drop_last_column(content: bytes) -> bytes:
    return b"\r\n".join(line.rsplit(b";", 1)[0] for line in content.split(b"\r\n") if line)


def rename_a_category(content: bytes) -> bytes:
    return content.replace("Céu Claro".encode("latin-1"), b"Ceu limpo")


def km_with_decimal_point(content: bytes) -> bytes:
    lines = content.split(b"\r\n")
    fields = lines[1].split(b";")
    fields[6] = b"136.9"
    lines[1] = b";".join(fields)
    return b"\r\n".join(lines)


@pytest.mark.parametrize(
    ("break_file", "expected"),
    [
        pytest.param(replace_in_header(b'"km"', b'"km_marker"'), "km_marker", id="renamed_column"),
        pytest.param(
            replace_in_header(b'"condicao_metereologica"', b'"condicao_meteorologica"'),
            "condicao_meteorologica",
            id="typo_in_column_name_fixed",
        ),
        pytest.param(drop_last_column, "uop", id="dropped_column"),
        pytest.param(reencode_as_utf8, "dia_semana", id="utf8_encoding"),
        pytest.param(comma_separated, "id", id="comma_separator"),
        pytest.param(rename_a_category, "condicao_metereologica", id="renamed_category"),
        pytest.param(km_with_decimal_point, "km", id="decimal_point"),
    ],
)
def test_a_broken_copy_of_the_sample_fails(
    tmp_path: Path, break_file: Callable[[bytes], bytes], expected: str
) -> None:
    broken = tmp_path / "broken.csv"
    broken.write_bytes(break_file(SAMPLE.read_bytes()))

    with pytest.raises(pe.SchemaErrors) as error:
        validate_raw(read_raw(broken))

    cases = error.value.failure_cases
    assert expected in set(cases["column"]) | set(cases["failure_case"].astype(str))
