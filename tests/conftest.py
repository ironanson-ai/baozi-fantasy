import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fantasy.analysis.service import Analysis  # noqa: E402
from fantasy.data.bundle import load_bundle  # noqa: E402
from fantasy.data.demo import DemoSource  # noqa: E402


@pytest.fixture(scope="session")
def demo():
    return DemoSource()


@pytest.fixture(scope="session")
def bundle(demo):
    return load_bundle(demo)


@pytest.fixture(scope="session")
def analysis(bundle):
    return Analysis(bundle)
