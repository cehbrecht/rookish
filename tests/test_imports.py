import os
from pathlib import Path
import subprocess  # noqa: S404 - fresh interpreter needed to verify import side effects
import sys

import pytest

import rookish


@pytest.mark.parametrize("module", ["rookish", "rookish.operators", "rookish.synthetic"])
def test_import_without_wps_initialization(module, tmp_path):
    script = f"""
import importlib
import sys

# Block PyWPS to prove these modules can be used independently of the service.
sys.modules["pywps"] = None
importlib.import_module({module!r})
assert "rookish.wsgi" not in sys.modules
assert "rookish.processes" not in sys.modules
"""
    subprocess.run(  # noqa: S603 - fixed interpreter and locally constructed import check
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(Path(rookish.__file__).parent.parent)},
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert not list(tmp_path.iterdir())
