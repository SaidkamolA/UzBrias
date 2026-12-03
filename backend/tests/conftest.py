"""Enable the repository package for the pytest console script in an uninstalled checkout."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "backend", ROOT / "ML"):
    sys.path.insert(0, str(_p))

