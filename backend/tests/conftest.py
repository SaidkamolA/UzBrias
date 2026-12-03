"""Enable the repository package for the pytest console script in an uninstalled checkout."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "backend", ROOT / "ML"):
    sys.path.insert(0, str(_p))


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _default_criteria():
    """Every test starts and ends on the default scale: saved criteria (bidrig.criteria) change module globals."""
    from bidrig import criteria
    criteria.reset()
    yield
    criteria.reset()
    from app import data
    data._CACHE.clear()
