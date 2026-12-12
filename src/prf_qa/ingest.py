"""Download and read the yearly accident files that the PRF publishes as open data.

The PRF open data page links one zip file per year, hosted on Google Drive. Each zip holds a
single CSV with one row per accident ("agrupados por ocorrencia"), named ``datatran<year>``.
"""

import io
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path

#: Google Drive file ids of ``datatran<year>.zip``, taken from the PRF open data page:
#: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf
DRIVE_FILE_IDS: dict[int, str] = {
    2007: "1EFpZF5F6cB0DOHd2Uxnj7X948WE69a8e",
    2008: "1_OSeHlyKJw8cIhMS_JzSg1RlYX8k6vSG",
    2009: "1qkVatg0pC_zosuBs0NCSgEXDJvBbnTYC",
    2010: "1_yU6FRh8M7USjiChQwyF20NtY48GTmEX",
    2011: "1HHhgLF-kSR6Gde2qOaTXL3T5ieD33hpG",
    2012: "18Yz2prqKSLthrMmW-73vrOiDmKTCL6xE",
    2013: "1p_7lw9RzkINfscYAZSmc-Z9Ci4ZPJyEr",
    2014: "1FpF5wTBsRDkEhLm3z2g8XDiXr9SO9Uk8",
    2015: "1DyqR5FFcwGsamSag-fGm13feQt0Y-3Da",
    2016: "16qooQl_ySoW61CrtsBbreBVNPYlEkoYm",
    2017: "1HPLWt5f_l4RIX3tKjI4tUXyZOev52W0N",
    2018: "1cM4IgGMIiR-u4gBIH5IEe3DcvBvUzedi",
    2019: "1pN3fn2wY34GH6cY-gKfbxRJJBFE0lb_l",
    2020: "1esu6IiH5TVTxFoedv6DBGDd01Gvi8785",
    2021: "12xH8LX9aN2gObR766YN3cMcuycwyCJDz",
    2022: "1PRQjuV5gOn_nn6UNvaJyVURDIfbSAK4-",
    2023: "1-WO3SfNrwwZ5_l7fRTiwBKRw7mi1-HUq",
    2024: "14lB0vqMFkaZj8HZ44b0njYgxs9nAN8KO",
    2025: "1-G3MdmHBt6CprDwcW99xxC4BZ2DU5ryR",
    2026: "1A3IirNm0AzRaSosA1IS94DOVmvKsn0Ol",
}

DEFAULT_DATA_DIR = Path("data/raw")
DOWNLOAD_TIMEOUT_SECONDS = 60

#: Fetches the body of a URL. Tests pass a fake one so they never touch the network.
Fetcher = Callable[[str], bytes]


class DownloadError(RuntimeError):
    """The server did not return the expected zip file."""


def download_url(year: int) -> str:
    """Return the direct download URL of the accident file for ``year``."""
    try:
        file_id = DRIVE_FILE_IDS[year]
    except KeyError:
        known = f"{min(DRIVE_FILE_IDS)}-{max(DRIVE_FILE_IDS)}"
        raise ValueError(
            f"no PRF accident file is known for {year} (known years: {known})"
        ) from None
    return f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"


def http_get(url: str) -> bytes:
    """Fetch ``url`` over HTTP and return the response body."""
    with urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
        body: bytes = response.read()
    return body


def download(year: int, data_dir: Path = DEFAULT_DATA_DIR, fetch: Fetcher = http_get) -> Path:
    """Download the accident file for ``year`` into ``data_dir`` and return its path.

    A file already in ``data_dir`` is reused without downloading it again. The file is written
    under a temporary name first, so an interrupted download never leaves a broken cache.
    """
    target = data_dir / f"datatran{year}.zip"
    if target.exists():
        return target

    body = fetch(download_url(year))
    if not zipfile.is_zipfile(io.BytesIO(body)):
        raise DownloadError(
            f"the download for {year} is not a zip file; Google Drive may have returned a "
            "warning or quota page instead"
        )

    data_dir.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".zip.part")
    partial.write_bytes(body)
    partial.replace(target)
    return target
