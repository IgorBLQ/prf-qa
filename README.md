# prf-qa

[![Tests](https://github.com/IgorBLQ/prf-qa/actions/workflows/tests.yml/badge.svg)](https://github.com/IgorBLQ/prf-qa/actions/workflows/tests.yml)
[![Data](https://github.com/IgorBLQ/prf-qa/actions/workflows/data.yml/badge.svg)](https://github.com/IgorBLQ/prf-qa/actions/workflows/data.yml)

Data quality and drift checks for the open accident data of Brazil's Federal Highway Police (PRF).

The project reads the yearly accident CSV files that the PRF publishes as open data, checks them
against data contracts, reports quality problems and measures how the data drifts from one year
to the next. Most of the work is in the tests: unit, property-based, contract and end-to-end.

> Work in progress. The plan and its progress are tracked in the repository's issues and project board.

## Data source

[Dados Abertos da PRF](https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf),
accidents on federal highways, one CSV file per year.

## Development

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync                      # create .venv with the dev tools
uv run pre-commit install    # run the checks before every commit
uv run pytest --cov=prf_qa   # tests with coverage
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow, the checks and the commit rules.

## License

[MIT](LICENSE)
