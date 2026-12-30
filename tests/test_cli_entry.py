"""Exercise the installed entry point even without optional prediction packages."""
from importlib.metadata import distribution
import sys
import unittest
from unittest.mock import patch


class ConsoleEntryTests(unittest.TestCase):
    def test_missing_extra_has_install_instructions(self):
        entry, = distribution("globalforms-metric-pilot").entry_points.select(
            group="console_scripts", name="globalforms")
        from typer.testing import CliRunner

        with patch.dict(sys.modules, {"globalforms.predict": None}):
            result = CliRunner().invoke(entry.load(), ["inspect", "local"], terminal_width=160)
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("Python 3.11", result.output)
        self.assertIn("uv sync --locked --extra predict", result.output)
