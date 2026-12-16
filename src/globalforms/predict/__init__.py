"""Optional prediction API installed with the predict extra."""
import sys

if sys.version_info < (3, 11):
    raise ImportError("Prediction requires Python 3.11+ and the predict extra")

from .api import Prediction, predict, run
from .options import Strategy

__all__ = ["Strategy", "Prediction", "predict", "run"]
