import tomllib
from pathlib import Path

import prf_qa

PYPROJECT = Path(__file__).parents[1] / "pyproject.toml"


def test_version_matches_pyproject() -> None:
    project = tomllib.loads(PYPROJECT.read_text())["project"]
    assert prf_qa.__version__ == project["version"]
