# prf-qa

[![Tests](https://github.com/IgorBLQ/prf-qa/actions/workflows/tests.yml/badge.svg)](https://github.com/IgorBLQ/prf-qa/actions/workflows/tests.yml)
[![Data](https://github.com/IgorBLQ/prf-qa/actions/workflows/data.yml/badge.svg)](https://github.com/IgorBLQ/prf-qa/actions/workflows/data.yml)

Data quality and drift checks for the open accident data of Brazil's Federal Highway Police (PRF).

The project reads the yearly accident files that the PRF publishes as open data, checks them
against data contracts, reports quality problems and measures how the data drifts from one year
to the next. Most of the work is in the tests: unit, contract, property-based and end-to-end,
plus a weekly run against the newest real file.

## What it finds

On the ten years from 2017 to 2026 (694 thousand accidents, the 2026 file ends on 31 October),
`prf-qa report 2017-2026` writes [this report](docs/report-2017-2026.md). The main findings:

- **The pandemic changed how many accidents happened, not what kind.** ADWIN finds daily
  accidents falling from 182 to 138 on 2020-03-26 and coming back to 177 on 2020-06-07. Between
  2019 and 2020 no column drifts: the PSI of every category stays below 0.01 and the KS
  statistic of every number below 0.02.
- **The list of causes changed in 2021.** Between 2020 and 2021 the PSI of `causa_acidente` is
  9.33 and that of `tipo_acidente` 1.86, far above the 0.25 that marks high drift. The PRF
  adopted new names for the causes; a model trained on 2020 would not recognise 2021.
- **Road layouts became lists in 2023.** `tracado_via` drifts moderately (PSI 0.14) as the
  share of accidents recorded with several layouts, such as `Reta;Declive`, doubles from 12% to
  24%.
- **About 5% of the rows do not add up.** In every year, `pessoas` differs from the sum of the
  dead, injured, unhurt and unknown in 4.6% to 5.6% of the accidents.
- **53 accidents of 2017 fall outside Brazil**, and none of any other year: 7 at (0, 0), 3
  whose coordinates lost the decimal comma (`-23324903`) and the rest with mangled degrees, such
  as a longitude of `-405.96`. The rest of the quality rules (impossible km, dates outside the year,
  weekday that does not match the date, injured that do not add up) find nothing in any year.
- **Possible duplicates:** 59 to 170 accidents a year share the moment, state, highway and km
  with another one under a different id.

## Usage

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run prf-qa download 2017-2026     # into data/raw/, skipping the files already there
uv run prf-qa report 2017-2026       # writes reports/report.md, in about 20 seconds
```

| Command | What it does |
|---|---|
| `prf-qa download <years>` | downloads the yearly files, keeping a local copy |
| `prf-qa check <years>` | checks each year against the raw contract and the quality rules |
| `prf-qa drift <years>` | PSI and KS between consecutive years, ADWIN on the daily series |
| `prf-qa report <years>` | writes all of it to one Markdown report (`--out` to choose where) |

Years are a list or ranges: `2019`, `2017-2026`, `2017-2018 2021`. The exit code is 0 when
every file was read and checked, 1 when a file breaks the raw contract or cannot be read, and 2
for a missing file or a bad argument. Failed quality rules do not change it: measuring them is
the point.

## How it works

```
download ──> read_raw ──> raw contract ──> clean ──> clean contract ──┬──> quality rules
 (ingest)     (ingest)      (schema)       (clean)      (schema)      ├──> PSI / KS   (drift)
                                                                      └──> ADWIN      (adwin)
                                                                               │
                                                                        report / cli
```

| Module | Role |
|---|---|
| `ingest` | downloads a year and reads it, zipped or not, with every column as text |
| `schema` | the raw contract (what can be read) and the clean contract (what analysis gets), with pandera |
| `clean` | parses ids, decimal commas, dates and times; normalises the category text |
| `checks` | nine quality rules that keep the offending rows |
| `drift` | Population Stability Index for categories and the Kolmogorov-Smirnov statistic for numbers, with none / moderate / high levels |
| `adwin` | change points in the daily accidents, deaths and fatal share, with river's ADWIN |
| `report`, `cli` | the Markdown report and the `prf-qa` commands |

The raw contract accepts the known oddities of the PRF files, such as `NA` written as text, round
ids in scientific notation (`2e+05`) and coordinates without a decimal comma, so that they reach
the quality rules and get counted instead of stopping the pipeline. Only the 2017-2026 layout (30
columns) is supported.

## Test strategy

241 tests run by default, with 100% branch coverage and no network; one more downloads a real
file.

| Level | Where | What it checks |
|---|---|---|
| Unit | `test_clean.py`, `test_checks.py`, `test_drift.py`, `test_adwin.py`, ... | each conversion, rule and measure on hand-written cases, including PSI and KS values computed by hand |
| Contract | `test_schema_raw.py`, `test_contract_sample.py` | the raw contract against a committed sample of 300 real rows, and broken copies of it that must fail |
| Property-based | `test_clean_properties.py`, `test_drift.py`, `test_adwin.py` | with `hypothesis`: any frame the raw contract accepts cleans into a valid frame; PSI is zero for the same sample, never negative and symmetric; a constant series has no change point |
| Statistical | `test_adwin.py` | a level shift injected at a known day is found within 30 days; stable series with fixed seeds raise no alarm |
| CLI | `test_cli.py`, `test_report.py` | arguments, every exit code, every report section |
| End-to-end | `test_e2e.py` | the installed `prf-qa` executable on the sample, in a temporary folder |
| Real data | `test_ingest_network.py`, [`Data` workflow](.github/workflows/data.yml) | every Monday, the newest PRF file is downloaded and checked, so a format change shows up as a failing run |
| Mutation | [`mutmut`](https://github.com/boxed/mutmut) on `clean` and `drift` | the tests fail when the code is changed on purpose |

The property-based tests earned their place: `hypothesis` found seven gaps in the first version
of the raw contract, each a file the contract accepted but the cleaning step could not handle:

- `\d` also matches digits of other scripts, such as `٠` (U+0660);
- `0000-00-00` and `25:00:00` matched the date and time formats;
- ids `0` and `007`, and the same id written as `1` and `1e+00`;
- blank text or `NA` in required columns;
- digit strings too long for a 64-bit integer;
- dates outside 1677-2262, which nanosecond timestamps cannot hold.

Mutation testing checks the tests themselves: `mutmut` makes 220 small changes to the cleaning
and drift code (a `==` turned into `!=`, a string altered, an argument dropped) and runs the
tests against each. **219 of the 220 mutants are killed (99.5%).** The survivor turns
`astype("float64")` into `astype(None)`, which pandas also reads as `float64`, so no test can tell
them apart. The first run killed 219 of 236; the gaps it found were fixed:

- the error message of `parse_id` and the `level` column and index of the drift table were not
  checked;
- a test fixture cleaned the sample once per module, so mutmut could not tell which tests rely
  on `clean()`;
- some arguments could not change the result (defaults written out, `zip(strict=True)` over two
  aligned series), so their mutants could never be killed; that code was simplified.

Every pull request also runs `ruff`, `mypy --strict` on the code and the tests, the tests on
Python 3.12 and 3.13, and a check that every commit follows Conventional Commits.

## Data source

[Dados Abertos da PRF](https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf),
accidents on federal highways, one file per year (`datatran<year>.zip`), Latin-1 text separated by
semicolons.

## Development

```bash
uv sync                      # create .venv with the dev tools
uv run pre-commit install    # run the checks before every commit
uv run pytest --cov          # tests with coverage
uv run pytest -m network     # the tests that download real files
uv run mutmut run            # mutation testing of clean and drift, about a minute
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow, the checks and the commit rules.

## License

[MIT](LICENSE)
