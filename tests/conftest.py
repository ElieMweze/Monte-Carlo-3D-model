import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_API", "pyside6")
EXAMPLES = Path(__file__).resolve().parents[1] / "mwezemc3d" / "examples"


@pytest.fixture
def examples():
    return EXAMPLES
