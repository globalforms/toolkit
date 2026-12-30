"""Exercise the installed entry point even without optional prediction packages."""
from importlib.metadata import distribution
import sys
import unittest
from unittest.mock import patch


class ConsoleEntryTests(unittest.TestCase):
    def test_missing_extra_has_install_instructions(self):
        entry, = distribution("globalforms-metric-pilot").entry_points.select(
            group="console_scripts", name="globalforms")
        with patch.dict(sys.modules, {"globalforms.predict.cli": None}):
            with self.assertRaisesRegex(SystemExit, "Python 3.11.*uv sync --locked --extra predict"):
                entry.load()()
