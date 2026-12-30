"""Firmware builds for the boards under test."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from .targets import CACHE, ROOT

XPACK = Path(os.environ.get("FPVTB_ARM_GCC", ROOT / ".cache" / "toolchains" / "xpack-arm-none-eabi-gcc-10.3.1-2.3"))


def am32_dir() -> Path:
    return CACHE / "targets" / "am32"


def am32_build(target: str, src: Path | None = None) -> Path:
    """Build one AM32 target and return the .bin path."""
    src = src or am32_dir()
    prefix = str(XPACK / "bin" / "arm-none-eabi-")
    proc = subprocess.run(["make", "-j4", f"ARM_SDK_PREFIX={prefix}", target], cwd=src, capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(proc.stdout[-3000:] + proc.stderr[-3000:])
    bins = sorted((src / "obj").glob(f"AM32_{target}_*.bin"), key=lambda p: p.stat().st_mtime)
    if not bins:
        raise RuntimeError(f"no binary for {target}")
    return bins[-1]


def am32_target_defines(target: str, src: Path | None = None) -> dict[str, str]:
    """The #define block for one target in Inc/targets.h."""
    text = ((src or am32_dir()) / "Inc" / "targets.h").read_text()
    m = re.search(r"#ifdef " + re.escape(target) + r"\n(.*?)#endif", text, re.S)
    if not m:
        raise KeyError(target)
    out = {}
    for line in m.group(1).splitlines():
        d = re.match(r"\s*#define\s+(\w+)\s*(.*?)\s*(//.*)?$", line)
        if d:
            out[d.group(1)] = d.group(2)
    return out
