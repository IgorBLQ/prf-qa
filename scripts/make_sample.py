"""Cut a small sample of real rows out of a yearly PRF file, keeping its exact bytes.

The sample is the fixture of the contract tests, so it keeps every line as published (encoding,
quotes, CRLF) and makes sure the odd cases are in it: ids in scientific notation, NA written as
text, an empty accident type, several road layouts in one field, and at least one accident per
state. The rest is a random draw with a fixed seed, in the original order.

Usage: uv run python scripts/make_sample.py data/raw/datatran2019.zip tests/fixtures/sample_2019.csv
"""

import random
import sys
import zipfile
from pathlib import Path

from prf_qa.ingest import CSV_ENCODING, read_raw
from prf_qa.schema import MISSING_MARKERS

SAMPLE_SIZE = 300
SEED = 2019


def pick_rows(path: Path, size: int = SAMPLE_SIZE, seed: int = SEED) -> list[int]:
    """Return the sorted positions of the data rows that go into the sample."""
    frame = read_raw(path)
    wanted: set[int] = set()

    odd_cases = [
        frame["id"].str.contains("e", regex=False),
        frame.isin(MISSING_MARKERS).any(axis=1),
        frame["tipo_acidente"].isna(),
        frame["tracado_via"].str.contains(";", regex=False),
    ]
    for mask in odd_cases:
        wanted.update(frame.index[mask][:5].tolist())

    for _, rows in frame.groupby("uf"):
        wanted.add(int(rows.index[0]))

    rest = sorted(set(frame.index.tolist()) - wanted)
    wanted.update(random.Random(seed).sample(rest, max(size - len(wanted), 0)))
    return sorted(wanted)


def raw_lines(path: Path) -> list[bytes]:
    """Return the lines of the CSV inside the zip, each with its original line ending."""
    with zipfile.ZipFile(path) as archive:
        (member,) = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        return archive.read(member).splitlines(keepends=True)


def make_sample(source: Path, target: Path) -> int:
    rows = pick_rows(source)
    lines = raw_lines(source)
    header, data = lines[0], lines[1:]
    if len(data) != len(read_raw(source)):
        raise ValueError("rows and lines differ: a field spans more than one line")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(header + b"".join(data[row] for row in rows))
    return len(rows)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: make_sample.py <datatran<year>.zip> <sample.csv>", file=sys.stderr)
        return 2
    count = make_sample(Path(argv[1]), Path(argv[2]))
    print(f"wrote {count} rows ({CSV_ENCODING}) to {argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
