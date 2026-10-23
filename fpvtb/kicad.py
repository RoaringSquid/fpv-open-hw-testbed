"""Run kicad-cli (native or pinned Docker image) and normalise its reports.

ERC/DRC on real open boards is never clean, so every check here is relative:
a change is judged by the violations it *adds* compared with the pristine
upstream design, checked in the same pinned KiCad environment.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

KICAD_IMAGE = os.environ.get(
    "FPVTB_KICAD_IMAGE",
    "kicad/kicad:10.0@sha256:3224d1bf143185ecc1bd3a1082a36f37f0f4e59d707983a16515a845e3737fc6",
)


# Violation types whose reported instances vary between identical runs of
# KiCad 10.0.7 DRC (observed: solder_mask_bridge on OpenESC 20x20 returned 69,
# 91 and 94 items on three runs of the same file). They are reported but never
# used to pass or fail a change. tests/test_determinism.py re-checks this list.
UNSTABLE_TYPES = frozenset({"solder_mask_bridge"})


@lru_cache(maxsize=1)
def _native() -> bool:
    mode = os.environ.get("FPVTB_KICAD", "auto")
    if mode in ("native", "docker"):
        return mode == "native"
    exe = shutil.which("kicad-cli")
    if not exe:
        return False
    out = subprocess.run([exe, "version"], capture_output=True, text=True).stdout.strip()
    return out.startswith("10.")


def run(args: list[str], *mounts: Path, check: bool = True, cmd: str = "kicad-cli") -> subprocess.CompletedProcess:
    """Run a KiCad tool. In Docker mode every mount is bound at the same path,
    so absolute paths in ``args`` work unchanged inside the container."""
    if _native():
        full = [cmd, *args]
    else:
        full = ["docker", "run", "--rm", "-e", "HOME=/tmp", "-u", f"{os.getuid()}:{os.getgid()}"]
        for m in {Path(m).resolve() for m in mounts}:
            full += ["-v", f"{m}:{m}"]
        full += [KICAD_IMAGE, cmd, *args]
    proc = subprocess.run(full, capture_output=True, text=True)
    if check and proc.returncode not in (0, 5):  # 5 = violations found (with --exit-code-violations)
        raise RuntimeError(f"{' '.join(full)}\n{proc.stdout}\n{proc.stderr}")
    return proc


def version() -> str:
    return run(["version"]).stdout.strip().splitlines()[-1]


@dataclass(frozen=True)
class Violation:
    check: str  # "erc" | "drc"
    severity: str
    type: str
    description: str
    items: tuple[str, ...]  # item descriptions, sorted

    @property
    def key(self) -> tuple:
        # UUIDs are not used: KiCad regenerates some on save, and a scenario
        # copy must compare equal to its pristine source.
        return (self.check, self.type, self.items)


@dataclass
class Report:
    check: str
    violations: list[Violation] = field(default_factory=list)

    def counts(self) -> Counter:
        return Counter((v.severity, v.type) for v in self.violations)

    def keys(self) -> Counter:
        return Counter(v.key for v in self.violations)

    def stable(self) -> "Report":
        return Report(self.check, [v for v in self.violations if v.type not in UNSTABLE_TYPES])

    def added_since(self, base: "Report", include_unstable: bool = False) -> list[Violation]:
        remaining = base.keys()
        added = []
        for v in self.violations:
            if v.type in UNSTABLE_TYPES and not include_unstable:
                continue
            if remaining[v.key] > 0:
                remaining[v.key] -= 1
            else:
                added.append(v)
        return added

    def removed_since(self, base: "Report") -> list[Violation]:
        return base.added_since(self)


def _violation(check: str, raw: dict, kind: str | None = None) -> Violation:
    return Violation(
        check=check,
        severity=raw.get("severity", "error"),
        type=kind or raw.get("type", "?"),
        description=raw.get("description", ""),
        items=tuple(sorted(i.get("description", "") for i in raw.get("items", []))),
    )


def erc(sch: Path, out_dir: Path) -> Report:
    sch, out = Path(sch).resolve(), Path(out_dir).resolve() / f"{Path(sch).stem}.erc.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    run(["sch", "erc", "--format", "json", "--severity-all", "-o", str(out), str(sch)], sch.parent, out.parent)
    data = json.loads(out.read_text())
    return Report("erc", [_violation("erc", v) for s in data["sheets"] for v in s["violations"]])


def drc(pcb: Path, out_dir: Path, parity: bool = True) -> Report:
    pcb, out = Path(pcb).resolve(), Path(out_dir).resolve() / f"{Path(pcb).stem}.drc.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    args = ["pcb", "drc", "--format", "json", "--severity-all", "-o", str(out)]
    if parity:
        args.append("--schematic-parity")
    run([*args, str(pcb)], pcb.parent, out.parent)
    data = json.loads(out.read_text())
    vs = [_violation("drc", v) for v in data.get("violations", [])]
    vs += [_violation("drc", v, "unconnected_items") for v in data.get("unconnected_items", [])]
    vs += [_violation("drc", v) for v in data.get("schematic_parity", [])]
    return Report("drc", vs)


def export_bom(sch: Path, out: Path, fields: str = "Reference,Value,Footprint,${QUANTITY},MPN,LCSC") -> Path:
    sch, out = Path(sch).resolve(), Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    run(["sch", "export", "bom", "--fields", fields, "--group-by", "", "-o", str(out), str(sch)], sch.parent, out.parent)
    return out


def export_netlist(sch: Path, out: Path) -> Path:
    sch, out = Path(sch).resolve(), Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    run(["sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(sch)], sch.parent, out.parent)
    return out


def export_fab(pcb: Path, out_dir: Path) -> dict[str, list[Path]]:
    """Gerbers, drill, pick-and-place and STEP: the files a fab house needs."""
    pcb, out = Path(pcb).resolve(), Path(out_dir).resolve()
    (out / "gerber").mkdir(parents=True, exist_ok=True)
    run(["pcb", "export", "gerbers", "-o", str(out / "gerber"), str(pcb)], pcb.parent, out)
    run(["pcb", "export", "drill", "-o", str(out / "gerber") + "/", str(pcb)], pcb.parent, out)
    run(["pcb", "export", "pos", "--format", "csv", "--units", "mm", "-o", str(out / "pos.csv"), str(pcb)], pcb.parent, out)
    run(["pcb", "export", "step", "--subst-models", "-f", "-o", str(out / "board.step"), str(pcb)], pcb.parent, out, check=False)
    return {
        "gerber": sorted((out / "gerber").glob("*.g*")),
        "drill": sorted((out / "gerber").glob("*.drl")),
        "pos": [out / "pos.csv"],
        "step": [p for p in [out / "board.step"] if p.exists()],
    }
