"""Command-line interface: ``prf-qa download``, ``check``, ``drift`` and ``report``.

Exit codes: 0 when the files could be read and checked, 1 when a file breaks the raw contract or
cannot be read, 2 for a usage problem such as a missing file or an unknown year. Failed quality
rules do not change the exit code: measuring them is the point.
"""

import re
from pathlib import Path
from typing import Annotated, NoReturn

import pandas as pd
import pandera.errors
import typer

from prf_qa import ingest, report

app = typer.Typer(
    help="Data quality and drift checks for the PRF open accident data.",
    no_args_is_help=True,
    add_completion=False,
)

CONTRACT_BROKEN = 1
USAGE_ERROR = 2

Years = Annotated[
    list[str],
    typer.Argument(help="Years or ranges, such as 2019 or 2017-2026.", show_default=False),
]
DataDir = Annotated[Path, typer.Option("--data-dir", help="Where the yearly files are kept.")]


YEAR_OR_RANGE = re.compile(r"([0-9]{4})(?:-([0-9]{4}))?")


def parse_years(values: list[str]) -> list[int]:
    """Turn ``["2017-2019", "2021"]`` into ``[2017, 2018, 2019, 2021]``."""
    years: set[int] = set()
    for value in values:
        match = YEAR_OR_RANGE.fullmatch(value)
        if match is None:
            raise typer.BadParameter(f"{value!r} is not a year or a range of years")
        start = int(match[1])
        end = int(match[2] or start)
        if start > end:
            raise typer.BadParameter(f"{value!r} ends before it starts")
        years.update(range(start, end + 1))
    return sorted(years)


def fail(message: str, code: int) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code)


def load(years: list[int], data_dir: Path) -> dict[int, pd.DataFrame]:
    frames = {}
    for year in years:
        try:
            frames[year] = report.load_year(year, data_dir)
        except report.MissingFileError as error:
            fail(str(error), USAGE_ERROR)
        except pandera.errors.SchemaErrors as error:
            cases = error.failure_cases
            details = cases[["column", "check"]].drop_duplicates().head(10).to_string(index=False)
            fail(
                f"the {year} file breaks the raw contract in {len(cases)} places:\n{details}",
                CONTRACT_BROKEN,
            )
        except ingest.RawFileError as error:
            fail(f"cannot read the {year} file: {error}", CONTRACT_BROKEN)
        typer.echo(f"{year}: {len(frames[year]):,} rows", err=True)
    return frames


@app.command()
def download(years: Years, data_dir: DataDir = ingest.DEFAULT_DATA_DIR) -> None:
    """Download the yearly accident files, skipping the ones already there."""
    for year in parse_years(years):
        try:
            path = ingest.download(year, data_dir)
        except ValueError as error:
            fail(str(error), USAGE_ERROR)
        except ingest.DownloadError as error:
            fail(str(error), CONTRACT_BROKEN)
        typer.echo(str(path))


@app.command()
def check(years: Years, data_dir: DataDir = ingest.DEFAULT_DATA_DIR) -> None:
    """Check each year against the raw contract and the quality rules."""
    built = report.build(load(parse_years(years), data_dir))
    typer.echo(report.quality_section(built))


@app.command("drift")
def drift_command(years: Years, data_dir: DataDir = ingest.DEFAULT_DATA_DIR) -> None:
    """Measure drift between consecutive years and find change points in the daily series."""
    built = report.build(load(parse_years(years), data_dir))
    typer.echo(report.drift_section(built))
    typer.echo(report.changes_section(built))


@app.command("report")
def report_command(
    years: Years,
    data_dir: DataDir = ingest.DEFAULT_DATA_DIR,
    out: Annotated[Path, typer.Option(help="Where to write the report.")] = Path(
        "reports/report.md"
    ),
) -> None:
    """Write the quality and drift results to one Markdown report."""
    built = report.build(load(parse_years(years), data_dir))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report.render(built), encoding="utf-8")
    typer.echo(str(out))
