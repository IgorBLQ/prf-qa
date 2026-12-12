import io
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from prf_qa import ingest

# Two rows in the format of the 2019+ files: latin-1, ";", CRLF, quoted text, decimal comma.
HEADER = '"id";"dia_semana";"km";"municipio";"latitude";"uop"'
ROWS = [
    '182256;"terça-feira";136,9;"RUSSAS";-4,766018;"NA"',
    '182257;"sábado";;"SÃO JOSÉ";;"UOP01-DEL03-CE"',
]
CSV_BYTES = "\r\n".join([HEADER, *ROWS, ""]).encode("latin-1")


def write_zip(path: Path, members: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return path


@pytest.fixture
def zipped(tmp_path: Path) -> Path:
    return write_zip(tmp_path / "datatran2019.zip", {"datatran2019.csv": CSV_BYTES})


def test_reads_the_csv_inside_the_zip(zipped: Path) -> None:
    frame = ingest.read_raw(zipped)

    assert list(frame.columns) == ["id", "dia_semana", "km", "municipio", "latitude", "uop"]
    assert len(frame) == 2


def test_reads_a_plain_csv_file(tmp_path: Path, zipped: Path) -> None:
    plain = tmp_path / "datatran2019.csv"
    plain.write_bytes(CSV_BYTES)

    pd.testing.assert_frame_equal(ingest.read_raw(plain), ingest.read_raw(zipped))


def test_decodes_latin_1_text(zipped: Path) -> None:
    frame = ingest.read_raw(zipped)

    assert frame.loc[0, "dia_semana"] == "terça-feira"
    assert frame.loc[1, "municipio"] == "SÃO JOSÉ"


def test_keeps_every_column_as_text(zipped: Path) -> None:
    frame = ingest.read_raw(zipped)

    assert frame.loc[0, "id"] == "182256"
    assert frame.loc[0, "km"] == "136,9"
    assert frame.loc[0, "latitude"] == "-4,766018"


def test_only_empty_fields_are_missing(zipped: Path) -> None:
    frame = ingest.read_raw(zipped)

    assert pd.isna(frame.loc[1, "km"])
    assert pd.isna(frame.loc[1, "latitude"])
    assert frame.loc[0, "uop"] == "NA"


def test_ignores_files_that_are_not_csv_in_the_zip(tmp_path: Path) -> None:
    path = write_zip(
        tmp_path / "datatran2019.zip",
        {"leia-me.txt": b"notes", "datatran2019.csv": CSV_BYTES},
    )

    assert len(ingest.read_raw(path)) == 2


@pytest.mark.parametrize(
    "members",
    [
        {"leia-me.txt": b"notes"},
        {"a.csv": CSV_BYTES, "b.csv": CSV_BYTES},
    ],
)
def test_rejects_a_zip_without_exactly_one_csv(tmp_path: Path, members: dict[str, bytes]) -> None:
    path = write_zip(tmp_path / "datatran2019.zip", members)

    with pytest.raises(ingest.RawFileError, match="exactly one CSV"):
        ingest.read_raw(path)


def test_round_trip_through_download_and_read(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("datatran2019.csv", CSV_BYTES)

    path = ingest.download(2019, data_dir=tmp_path, fetch=lambda url: buffer.getvalue())

    assert ingest.read_raw(path)["id"].tolist() == ["182256", "182257"]
