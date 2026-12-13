"""Run the quality checks and drift measures on yearly files and write the results as Markdown."""

import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from prf_qa import adwin, drift
from prf_qa.checks import RULES, RuleResult, run_checks
from prf_qa.clean import clean
from prf_qa.ingest import read_raw
from prf_qa.schema import validate_raw


class MissingFileError(FileNotFoundError):
    """No accident file for a year was found in the data directory."""


def find_file(year: int, data_dir: Path) -> Path:
    """The file for ``year`` in ``data_dir``: the zip as downloaded, or a CSV taken out of it."""
    for suffix in (".zip", ".csv"):
        path = data_dir / f"datatran{year}{suffix}"
        if path.exists():
            return path
    raise MissingFileError(f"no file for {year} in {data_dir}; run `prf-qa download {year}`")


def load_year(year: int, data_dir: Path) -> pd.DataFrame:
    """Read, check against the raw contract and clean the file of one year."""
    return clean(validate_raw(read_raw(find_file(year, data_dir))))


@dataclass(frozen=True)
class Report:
    rows: dict[int, int]
    quality: dict[int, list[RuleResult]]
    drift: dict[tuple[int, int], list[drift.ColumnDrift]]
    changes: list[adwin.Change]

    @property
    def years(self) -> list[int]:
        return sorted(self.rows)


def build(frames: dict[int, pd.DataFrame]) -> Report:
    """Run every check and drift measure on cleaned frames keyed by year."""
    years = sorted(frames)
    return Report(
        rows={year: len(frames[year]) for year in years},
        quality={year: run_checks(frames[year], year) for year in years},
        drift={
            (before, after): drift.compare(frames[before], frames[after])
            for before, after in itertools.pairwise(years)
        },
        changes=adwin.detect_all(pd.concat([frames[year] for year in years], ignore_index=True)),
    )


def markdown_table(
    header: Sequence[str], rows: Sequence[Sequence[str]], align: str | None = None
) -> str:
    """A Markdown table. ``align`` has an ``l`` or ``r`` per column; by default the first column
    is aligned left and the others, numbers, right."""
    align = align or "l" + "r" * (len(header) - 1)
    marks = [":---" if side == "l" else "---:" for side in align]
    lines = [header, marks, *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def _year_range(years: list[int]) -> str:
    return f"{years[0]}-{years[-1]}" if len(years) > 1 else str(years[0])


def _mark(value: float, level: drift.Level) -> str:
    text = f"{value:.3f}"
    if level is drift.Level.HIGH:
        return f"**{text}**"
    if level is drift.Level.MODERATE:
        return f"*{text}*"
    return text


def _count(failures: int, share: float) -> str:
    if not failures:
        return "0"
    return f"{failures:,} ({'<0.1%' if share < 0.001 else f'{share:.1%}'})"


def quality_section(report: Report) -> str:
    years = report.years
    header = ["Rule", *map(str, years)]
    rows = [["Rows", *(f"{report.rows[year]:,}" for year in years)]]
    for index, rule in enumerate(RULES):
        cells = []
        for year in years:
            result = report.quality[year][index]
            cells.append(_count(result.failures, result.share))
        rows.append([f"`{rule.name}`", *cells])
    rules = "\n".join(f"- `{rule.name}`: {rule.description}" for rule in RULES)
    return (
        "## Data quality\n\n"
        "Rows that break each rule, and their share of the year.\n\n"
        f"{markdown_table(header, rows)}\n\n{rules}\n"
    )


def drift_section(report: Report) -> str:
    if not report.drift:
        return "## Drift between years\n\nDrift needs at least two years.\n"
    pairs = list(report.drift)
    labels = [f"{before}→{after}" for before, after in pairs]
    notable = [
        [label, f"`{d.column}`", d.method.upper(), f"{d.value:.3f}", str(d.level)]
        for label, pair in zip(labels, pairs, strict=True)
        for d in report.drift[pair]
        if d.level is not drift.Level.NONE
    ]
    summary = (
        markdown_table(["Years", "Column", "Method", "Value", "Level"], notable, "lllrl")
        if notable
        else "No column drifts beyond the moderate threshold."
    )
    columns = [(d.column, d.method) for d in report.drift[pairs[0]]]
    full = [
        [f"`{column}` ({method})", *(_mark(d.value, d.level) for d in by_column)]
        for (column, method), *by_column in zip(
            columns, *(report.drift[pair] for pair in pairs), strict=True
        )
    ]
    low, high = drift.PSI_THRESHOLDS
    ks_low, ks_high = drift.KS_THRESHOLDS
    return (
        "## Drift between years\n\n"
        f"PSI for categories (moderate from {low}, high from {high}) and the Kolmogorov-Smirnov "
        f"statistic for numbers (moderate from {ks_low}, high from {ks_high}), between each "
        "year and the next.\n\n"
        f"{summary}\n\n"
        "All columns, *moderate* and **high** marked:\n\n"
        f"{markdown_table(['Column', *labels], full)}\n"
    )


def changes_section(report: Report) -> str:
    intro = (
        "## Change points\n\n"
        "Days where ADWIN finds that a daily series changed level, with the mean of the "
        "stretch before and after.\n\n"
    )
    if not report.changes:
        return intro + "No change found.\n"
    rows = [
        [c.at.date().isoformat(), f"`{c.series}`", f"{c.mean_before:.2f}", f"{c.mean_after:.2f}"]
        for c in report.changes
    ]
    return intro + markdown_table(["Day", "Series", "Before", "After"], rows, "llrr") + "\n"


def render(report: Report) -> str:
    """The whole report as a Markdown document."""
    title = f"# PRF accident data {_year_range(report.years)}: quality and drift\n"
    return "\n".join(
        [title, quality_section(report), drift_section(report), changes_section(report)]
    )
