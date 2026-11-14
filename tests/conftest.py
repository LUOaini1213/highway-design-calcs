import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hwcalc import load_inputs  # noqa: E402
from hwcalc.run import compute  # noqa: E402


@pytest.fixture(scope="session")
def _inputs():
    return load_inputs()


@pytest.fixture()
def inputs(_inputs):
    return copy.deepcopy(_inputs)


@pytest.fixture(scope="session")
def computed():
    """(horizontal alignment, result blocks) recomputed in memory, nothing written."""
    return compute()
