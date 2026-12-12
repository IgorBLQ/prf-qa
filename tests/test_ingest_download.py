import io
import urllib.request
import zipfile
from pathlib import Path
from types import TracebackType

import pytest

from prf_qa import ingest


def make_zip(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return buffer.getvalue()


class FakeFetcher:
    """Answers every URL with the same body and remembers the URLs it was asked for."""

    def __init__(self, body: bytes) -> None:
        self.body = body
        self.urls: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.urls.append(url)
        return self.body


def test_download_url_uses_the_drive_id_of_the_year() -> None:
    url = ingest.download_url(2019)

    assert url.startswith("https://drive.usercontent.google.com/download?")
    assert f"id={ingest.DRIVE_FILE_IDS[2019]}" in url


def test_every_year_from_2007_to_2026_has_a_distinct_file() -> None:
    assert sorted(ingest.DRIVE_FILE_IDS) == list(range(2007, 2027))
    assert len(set(ingest.DRIVE_FILE_IDS.values())) == len(ingest.DRIVE_FILE_IDS)


@pytest.mark.parametrize("year", [2006, 2027])
def test_download_url_rejects_an_unknown_year(year: int) -> None:
    with pytest.raises(ValueError, match=f"no PRF accident file is known for {year}"):
        ingest.download_url(year)


def test_download_saves_the_zip_in_the_data_dir(tmp_path: Path) -> None:
    body = make_zip({"datatran2019.csv": b"id\n1\n"})
    fetch = FakeFetcher(body)

    path = ingest.download(2019, data_dir=tmp_path / "raw", fetch=fetch)

    assert path == tmp_path / "raw" / "datatran2019.zip"
    assert path.read_bytes() == body
    assert fetch.urls == [ingest.download_url(2019)]


def test_download_reuses_a_cached_file(tmp_path: Path) -> None:
    fetch = FakeFetcher(make_zip({"datatran2019.csv": b"id\n1\n"}))

    first = ingest.download(2019, data_dir=tmp_path, fetch=fetch)
    second = ingest.download(2019, data_dir=tmp_path, fetch=fetch)

    assert first == second
    assert len(fetch.urls) == 1


def test_download_rejects_a_body_that_is_not_a_zip(tmp_path: Path) -> None:
    fetch = FakeFetcher(b"<html>Google Drive can't scan this file for viruses</html>")

    with pytest.raises(ingest.DownloadError, match="not a zip file"):
        ingest.download(2019, data_dir=tmp_path, fetch=fetch)

    assert list(tmp_path.iterdir()) == []


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def read(self) -> bytes:
        return self.body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None


def test_http_get_returns_the_response_body(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, float]] = []

    def fake_urlopen(url: str, timeout: float) -> FakeResponse:
        calls.append((url, timeout))
        return FakeResponse(b"body")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    assert ingest.http_get("https://example.test/file") == b"body"
    assert calls == [("https://example.test/file", ingest.DOWNLOAD_TIMEOUT_SECONDS)]
