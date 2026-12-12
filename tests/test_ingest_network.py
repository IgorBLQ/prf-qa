"""Tests against the real PRF files. They need internet access and do not run by default.

Run them with ``uv run pytest -m network``.
"""

from pathlib import Path

import pytest

from prf_qa import ingest

pytestmark = pytest.mark.network


def test_downloads_and_reads_the_real_2019_file(tmp_path: Path) -> None:
    frame = ingest.read_raw(ingest.download(2019, data_dir=tmp_path))

    assert {"id", "data_inversa", "br", "km", "latitude", "longitude"} <= set(frame.columns)
    assert len(frame) > 50_000
