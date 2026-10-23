"""Netlist and BOM diffs: the checks that catch wrong-but-legal changes ERC misses."""
from __future__ import annotations

import csv
from pathlib import Path

from . import sexpr


def nets(netlist: Path) -> dict[str, frozenset[tuple[str, str]]]:
    """Map net name -> set of (ref, pin)."""
    root = sexpr.load(netlist)
    out = {}
    for net in sexpr.children(sexpr.child(root, "nets"), "net"):
        name = str(sexpr.child(net, "name")[1])
        out[name] = frozenset((str(sexpr.child(n, "ref")[1]), str(sexpr.child(n, "pin")[1])) for n in sexpr.children(net, "node"))
    return out


def pin_nets(netlist: Path) -> dict[tuple[str, str], str]:
    return {node: name for name, nodes in nets(netlist).items() for node in nodes}


def diff_pins(a: Path, b: Path) -> dict[tuple[str, str], tuple[str | None, str | None]]:
    """Every (ref, pin) whose net changed, appeared or vanished."""
    pa, pb = pin_nets(a), pin_nets(b)
    return {k: (pa.get(k), pb.get(k)) for k in pa.keys() | pb.keys() if pa.get(k) != pb.get(k)}


def bom_rows(path: Path) -> dict[str, dict[str, str]]:
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    return {r["Reference"]: r for r in rows}


def diff_bom(a: Path, b: Path) -> dict[str, dict[str, tuple[str, str]]]:
    ra, rb = bom_rows(a), bom_rows(b)
    out = {}
    for ref in ra.keys() | rb.keys():
        x, y = ra.get(ref, {}), rb.get(ref, {})
        changed = {k: (x.get(k, ""), y.get(k, "")) for k in x.keys() | y.keys() if x.get(k, "") != y.get(k, "")}
        if changed:
            out[ref] = changed
    return out
