# Contributing

## Setup

The project uses [uv](https://docs.astral.sh/uv/) for the Python version, the virtual environment
and the locked dependencies.

```bash
uv sync                      # Python 3.12 and the dev tools in .venv
uv run pre-commit install    # installs the pre-commit and commit-msg hooks
```

## Running the checks

| Command | What it does |
|---|---|
| `uv run pytest` | runs the tests |
| `uv run pytest --cov` | runs the tests with branch coverage; fails under 90% |
| `uv run ruff check .` | lints |
| `uv run ruff format .` | formats |
| `uv run mypy` | type checks `src/`, `tests/` and `scripts/` in strict mode |
| `uv run pre-commit run --all-files` | runs every hook on the whole repository |
| `uv run mutmut run` | mutation testing of `clean` and `drift`; `uv run mutmut results` lists the survivors |

CI runs the same commands on every pull request: the `Tests` workflow (lint, type checks and
tests on Python 3.12 and 3.13) and the `Commit messages` workflow.

## Workflow

1. Pick an issue from the [project board](https://github.com/IgorBLQ?tab=projects) and move it
   to **In Progress**.
2. Create a branch from `main` named `<type>/<short-topic>`, for example `feat/ingest` or
   `ci/commit-lint`.
3. Make small commits, one topic each. Add or change tests in the same branch as the code.
4. Open a pull request with `Closes #<issue>` in the description and move the issue to
   **In Review**.
5. Merge once every check is green. `main` only accepts changes through pull requests.

## Tests

- Tests never use the network. A test that needs it is marked `@pytest.mark.network` and does
  not run by default.
- Prefer small, explicit cases for unit tests and `hypothesis` for properties that must hold
  for any valid input.
- Random data uses a fixed seed, so a failure can be reproduced.

## Commit messages

Commits follow [Conventional Commits](https://www.conventionalcommits.org/), with the title and
body in English:

```
<type>(<optional scope>): <description>

<optional body explaining what changed and why>
```

| Type | Use it for |
|---|---|
| `feat` | a new feature |
| `fix` | a bug fix |
| `test` | adding or changing tests |
| `docs` | documentation only |
| `refactor` | code changes that neither fix a bug nor add a feature |
| `perf` | performance improvements |
| `style` | formatting, no code change |
| `build` | dependencies and packaging |
| `ci` | GitHub Actions workflows |
| `chore` | other maintenance (tooling, configuration) |
| `revert` | reverting a previous commit |

Rules checked automatically by `scripts/commit_msg_lint.py`:

- the header has at most 72 characters;
- the description starts with a lowercase letter and has no final period;
- the header uses only ASCII characters;
- a blank line separates the header from the body;
- body lines have at most 100 characters.

Write the description in the imperative mood ("add", "fix", not "added", "fixes").
The linter cannot check this, nor whether the text is really in English.

Examples:

```
feat(ingest): download the yearly accident file
test(clean): cover coordinates with a decimal comma
docs: explain the test strategy in the README
```

The check runs locally through the `commit-msg` hook and again on every pull request.
