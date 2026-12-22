"""Every test runs without a live database: role permissions come from the seeded grants."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import tests.api  # noqa: E402,F401  replaces the database lookup of role permissions
