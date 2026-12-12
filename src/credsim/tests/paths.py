"""Where things are, for tests. Computed from this file, so they hold for any editable checkout."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]  # src/credsim
SRC_DIR = PACKAGE_DIR.parent  # src
REPO_ROOT = SRC_DIR.parent  # the folder with pyproject.toml
SEED_DIR = REPO_ROOT / "seed"
CONTRACT_FIXTURES = PACKAGE_DIR / "contracts" / "fixtures"
