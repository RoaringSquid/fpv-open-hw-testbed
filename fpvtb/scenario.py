"""Data-driven change scenarios: apply edits to a copy of an upstream board,
re-run every deterministic check, and compare with the pristine design.

A scenario file (scenarios/*.yaml) says what to change and what the checks
must report. Positive scenarios prove a legitimate change leaves no new
violations; negative controls prove the harness notices a broken one.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from . import kicad, mutate, netlist
from .targets import CACHE, ROOT, Board, board

SCENARIOS = ROOT / "scenarios"


@dataclass
class Checked:
    erc: kicad.Report
    drc: kicad.Report
    bom: Path
    net: Path


@dataclass
class Outcome:
    scenario: dict
    erc_added: list[kicad.Violation] = field(default_factory=list)
    drc_added: list[kicad.Violation] = field(default_factory=list)
    bom_diff: dict = field(default_factory=dict)
    pin_diff: dict = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)

    def summary(self) -> dict:
        return {
            "id": self.scenario["id"],
            "erc_added": [f"{v.severity}:{v.type}" for v in self.erc_added],
            "drc_added": [f"{v.severity}:{v.type}" for v in self.drc_added],
            "bom_changed": {r: sorted(f) for r, f in self.bom_diff.items()},
            "pins_changed": sorted(f"{r}.{p}: {a} -> {b}" for (r, p), (a, b) in self.pin_diff.items()),
            "failures": self.failures,
        }


def _check(pro: Path, out: Path) -> Checked:
    sch, pcb = pro.with_suffix(".kicad_sch"), pro.with_suffix(".kicad_pcb")
    return Checked(
        erc=kicad.erc(sch, out),
        drc=kicad.drc(pcb, out),
        bom=kicad.export_bom(sch, out / "bom.csv"),
        net=kicad.export_netlist(sch, out / "netlist.net"),
    )


@lru_cache(maxsize=None)
def pristine(name: str) -> Checked:
    b = board(name)
    work = CACHE / "pristine" / f"{name}-{b.spec['commit'][:12]}"
    pro = work / "hw" / b.project.name
    if not pro.exists():
        b.copy_to(work / "hw")
    return _check(pro, work / "out")


def load_all() -> list[dict]:
    return [yaml.safe_load(p.read_text()) | {"_file": p.name} for p in sorted(SCENARIOS.glob("*.yaml"))]


def _apply(step: dict, pro: Path) -> None:
    (op, args), = step.items()
    hw = pro.parent
    sheets = sorted(hw.glob("*.kicad_sch"))
    pcb = pro.with_suffix(".kicad_pcb")
    if op == "set_field":
        f = hw / args["file"] if "file" in args else mutate.find_ref(sheets, args["ref"])
        mutate.set_field(f, args["ref"], args["field"], args["value"])
    elif op == "set_footprint_field":
        mutate.set_field(pcb, args["ref"], args["field"], args["value"], head="footprint")
    elif op == "set_fields_where":
        files = [hw / args["file"]] if "file" in args else [pcb]
        head = "symbol" if files[0].suffix == ".kicad_sch" else "footprint"
        for f in files:
            mutate.set_fields_where(f, args["match_field"], args["match_value"], args["field"], args["value"], head)
    elif op == "swap_labels":
        mutate.swap_labels(hw / args["file"], args["a"], args["b"], args.get("kind", "label"))
    elif op == "move_footprint":
        mutate.move_footprint(pcb, args["ref"], args["dx"], args["dy"])
    elif op == "delete_segments":
        mutate.delete_segments(pcb, args["net"], args.get("count", 1))
    else:
        raise ValueError(f"unknown op {op}")


def _expect_count(name: str, got: list, spec, failures: list[str]) -> None:
    if spec is None:
        return
    if isinstance(spec, int):
        spec = {"min": spec, "max": spec}
    n = len(got)
    if n < spec.get("min", 0) or n > spec.get("max", 10**9):
        failures.append(f"{name}: got {n} ({[v.type for v in got][:8]}), want {spec}")
    for t in spec.get("types", []):
        if not any(v.type == t for v in got):
            failures.append(f"{name}: expected a {t!r} violation, got {sorted({v.type for v in got})}")


def run(sc: dict, workdir: Path) -> Outcome:
    b: Board = board(sc["target"])
    base = pristine(sc["target"])
    pro = b.copy_to(workdir / "hw")
    for step in sc.get("steps", []):
        _apply(step, pro)
    got = _check(pro, workdir / "out")

    o = Outcome(sc)
    o.erc_added = got.erc.added_since(base.erc)
    o.drc_added = got.drc.added_since(base.drc)
    o.bom_diff = netlist.diff_bom(base.bom, got.bom)
    o.pin_diff = netlist.diff_pins(base.net, got.net)

    exp = sc.get("expect", {})
    _expect_count("erc_added", o.erc_added, exp.get("erc_added"), o.failures)
    _expect_count("drc_added", o.drc_added, exp.get("drc_added"), o.failures)
    if "bom_changed" in exp:
        want = {r: set(f) for r, f in (exp["bom_changed"] or {}).items()}
        have = {r: set(f) for r, f in o.bom_diff.items()}
        if "*" in want:  # any refs, but only these fields
            fields = want.pop("*")
            if not have or any(f - fields for f in have.values()):
                o.failures.append(f"bom_changed: want only fields {fields}, got {have}")
        if want and have != want:
            o.failures.append(f"bom_changed: want {want}, got {have}")
    if "pins_changed" in exp:
        spec = exp["pins_changed"]
        if isinstance(spec, int) and len(o.pin_diff) != spec:
            o.failures.append(f"pins_changed: want {spec}, got {len(o.pin_diff)}: {list(o.pin_diff.items())[:6]}")
        if isinstance(spec, list):
            want = {tuple(x.split(".", 1)) for x in spec}
            if set(o.pin_diff) != want:
                o.failures.append(f"pins_changed: want {sorted(want)}, got {sorted(o.pin_diff)}")
    (workdir / "outcome.json").write_text(json.dumps(o.summary(), indent=2))
    return o
