"""The toolchain is present and at the versions the plan assumes."""
import importlib
import subprocess

import pytest

from fpvtb import firmware, spice, targets


def test_kicad_is_v10(kicad_ready):
    assert kicad_ready.startswith("10."), kicad_ready


def test_ngspice_runs():
    if not spice.available():
        pytest.skip("ngspice not installed")
    v = spice.op("divider\nV1 in 0 10\nR1 in mid 1k\nR2 mid 0 1k\n")
    assert v["mid"] == pytest.approx(5.0, rel=1e-6)


@pytest.mark.parametrize("module", ["skidl", "build123d", "yaml"])
def test_python_tools_import(module):
    importlib.import_module(module)


def test_pinned_arm_gcc():
    gcc = firmware.XPACK / "bin" / "arm-none-eabi-gcc"
    if not gcc.exists():
        pytest.skip("xPack GCC 10.3.1 not installed")
    out = subprocess.run([str(gcc), "--version"], capture_output=True, text=True).stdout
    assert "10.3.1" in out


def test_freerouting_cli():
    java = targets.java25()
    jar = firmware.ROOT / ".cache" / "toolchains" / "freerouting-2.5.0.jar"
    if not jar.exists() or not java:
        pytest.skip("Freerouting 2.5 / Java 25 not installed")
    out = subprocess.run([java, "-jar", str(jar), "--help"], capture_output=True, text=True, timeout=120)
    assert "Specctra" in out.stdout + out.stderr
