import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def dataset(tmp_path_factory):
    """A freshly generated SYNTHÉTIQUE dataset (same seed as the committed one)."""
    from synthetic.build_dataset import build
    out = tmp_path_factory.mktemp("synthetic")
    build(out, verbose=False)
    return out
