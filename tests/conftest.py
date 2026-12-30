import shutil
import subprocess

import pytest

from fpvtb import kicad, targets


def _docker_ok() -> bool:
    return shutil.which("docker") is not None and subprocess.run(["docker", "info"], capture_output=True).returncode == 0


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: takes more than ~30 s")


@pytest.fixture(scope="session")
def kicad_ready():
    if not (kicad._native() or _docker_ok()):
        pytest.skip("neither KiCad 10 kicad-cli nor Docker is available (run scripts/setup_tooling.sh)")
    return kicad.version()


@pytest.fixture(scope="session")
def fetched():
    missing = [b.name for b in targets.boards() if not b.available()]
    if missing:
        pytest.skip(f"targets not fetched: {missing} (run scripts/fetch_targets.py)")
    return True
