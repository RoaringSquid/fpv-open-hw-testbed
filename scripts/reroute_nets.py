#!/usr/bin/env python3
"""Rip up the given nets on a copy of a board, autoroute with Freerouting,
import the result, and report DRC against the pristine board.

    scripts/reroute_nets.py openfc-lite /RP2350A/LED0 /RP2350A/BEEPER

Status (KiCad 10.0.7, Freerouting 2.5.0, OpenFC-Lite): the round trip works,
but the exported DSN presents zone-connected nets as unrouted, so the router
works on ~83 nets instead of 2, leaves 40 unrouted and adds clearance,
track-width and hole-clearance errors. Restricting the DSN to the target
nets is the next step (see docs/EXPLORATION_PLAN.md, phase 3).
"""
from __future__ import annotations

import collections
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fpvtb import kicad, scenario, targets  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
JAR = ROOT / ".cache" / "toolchains" / "freerouting-2.5.0.jar"
JAVA = targets.java25() or "java"
PARITY = {"footprint_symbol_field_mismatch", "footprint_symbol_mismatch", "missing_footprint",
          "extra_footprint", "net_conflict", "duplicate_footprints"}


def main(name: str, nets: list[str], passes: int = 3) -> int:
    b = targets.board(name)
    work = Path(tempfile.mkdtemp(prefix=f"reroute-{name}-"))
    pro = b.copy_to(work / "hw")
    pcb = pro.with_suffix(".kicad_pcb")
    kpy = ROOT / "fpvtb" / "kicad_py" / "dsn.py"
    kicad.run([str(kpy), "export", str(pcb), str(work / "board.dsn"), *nets], work, kpy.parent, cmd="python3")
    subprocess.run([JAVA, "-jar", str(JAR), "--gui.enabled=false", "-de", str(work / "board.dsn"),
                    "-do", str(work / "board.ses"), "-mp", str(passes), "-mt", "0"], check=True,
                   stdout=open(work / "freerouting.log", "w"), stderr=subprocess.STDOUT)
    routed = work / "routed.kicad_pcb"
    kicad.run([str(kpy), "import", str(work / "board.dsn")[:-4] + ".stripped.kicad_pcb",
               str(work / "board.ses"), str(routed)], work, kpy.parent, cmd="python3")
    base = kicad.Report("drc", [v for v in scenario.pristine(name).drc.violations if v.type not in PARITY])
    for label, p in (("stripped", work / "board.stripped.kicad_pcb"), ("routed", routed)):
        added = kicad.drc(p, work / "out", parity=False).added_since(base)
        added = [v for v in added if v.type != "lib_footprint_issues"]  # board copy outside its lib tables
        print(label, dict(collections.Counter(v.type for v in added)))
    print(f"work dir: {work}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2:]))
