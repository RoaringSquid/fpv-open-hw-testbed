"""Small ngspice helpers: write a deck, run it in batch mode, read node voltages."""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

_SI = {"T": 1e12, "G": 1e9, "M": 1e6, "k": 1e3, "K": 1e3, "m": 1e-3, "u": 1e-6, "µ": 1e-6, "n": 1e-9, "p": 1e-12, "R": 1.0}


def parse_value(v: str) -> float:
    """KiCad-style values: 10k, 4k7, 0.2mR, 15R, 4.7uF -> SI float."""
    m = re.fullmatch(r"\s*([\d.]+)\s*([TGMkKmuµnpR]?)(\d*)\s*(?:[ΩRFH]|Ohm)?\s*", v)
    if not m:
        raise ValueError(f"cannot parse component value {v!r}")
    num, prefix, frac = m.groups()
    if frac:  # 4k7 style
        num = f"{num}.{frac}"
    return float(num) * _SI.get(prefix, 1.0)


def available() -> bool:
    return shutil.which("ngspice") is not None


def op(deck: str) -> dict[str, float]:
    """Run a DC operating point and return {node: volts}."""
    with tempfile.TemporaryDirectory() as td:
        cir = Path(td) / "deck.cir"
        cir.write_text(deck.rstrip() + "\n.control\nop\nprint all\n.endc\n.end\n")
        out = subprocess.run(["ngspice", "-b", str(cir)], capture_output=True, text=True, timeout=60).stdout
    return {m.group(1).lower(): float(m.group(2)) for m in re.finditer(r"^\s*(?:v\()?([\w.]+)\)?\s*=\s*([-+\d.eE]+)", out, re.M)}
