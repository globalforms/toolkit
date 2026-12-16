"""Optional prediction API installed with the predict extra."""
import sys

if sys.version_info < (3, 11):
    raise ImportError("Prediction requires Python 3.11+ and the predict extra")

from .api import Prediction, predict, run

__all__ = ["Prediction", "predict", "run"]
