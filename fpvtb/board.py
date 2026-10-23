"""Read-only queries on a KiCad board: outline, mounting holes, footprints."""
from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

from . import sexpr


@dataclass(frozen=True)
class Hole:
    x: float
    y: float
    d: float


def _circle_3pt(a, b, c):
    (ax, ay), (bx, by), (cx, cy) = a, b, c
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    ux = ((ax**2 + ay**2) * (by - cy) + (bx**2 + by**2) * (cy - ay) + (cx**2 + cy**2) * (ay - by)) / d
    uy = ((ax**2 + ay**2) * (cx - bx) + (bx**2 + by**2) * (ax - cx) + (cx**2 + cy**2) * (bx - ax)) / d
    return ux, uy, math.hypot(ax - ux, ay - uy)


def _pt(node, name):
    n = sexpr.child(node, name)
    return float(n[1]), float(n[2])


def _layer(node):
    n = sexpr.child(node, "layer")
    return str(n[1]) if n else None


def mounting_holes(pcb: str | Path, d_min: float = 2.0, d_max: float = 4.5) -> list[Hole]:
    """Find M2/M3-class holes, whether drawn on Edge.Cuts (circles or arc
    pairs) or as NPTH/PTH pads. Centres closer than 0.05 mm are merged."""
    board = sexpr.load(pcb)
    found: list[Hole] = []
    for g in board[1:]:
        if not isinstance(g, list) or _layer(g) != "Edge.Cuts":
            continue
        if g[0] == "gr_circle":
            cx, cy = _pt(g, "center")
            ex, ey = _pt(g, "end")
            found.append(Hole(cx, cy, 2 * math.hypot(ex - cx, ey - cy)))
        elif g[0] == "gr_arc":
            c = _circle_3pt(_pt(g, "start"), _pt(g, "mid"), _pt(g, "end"))
            if c:
                found.append(Hole(c[0], c[1], 2 * c[2]))
    for fp in sexpr.children(board, "footprint"):
        fx, fy = _pt(fp, "at")
        for pad in sexpr.children(fp, "pad"):
            if pad[2] not in ("np_thru_hole", "thru_hole"):
                continue
            drill = sexpr.child(pad, "drill")
            px, py = _pt(pad, "at")
            if drill and len(drill) > 1 and drill[1] not in ("oval",):
                # pad positions are relative to the footprint; holes we care
                # about sit at the footprint origin, so rotation is ignored
                found.append(Hole(fx + px, fy + py, float(drill[1])))
    holes: list[Hole] = []
    for h in found:
        if not d_min <= h.d <= d_max:
            continue
        if any(math.hypot(h.x - o.x, h.y - o.y) < 0.05 for o in holes):
            continue
        holes.append(Hole(round(h.x, 3), round(h.y, 3), round(h.d, 3)))
    return holes


def mount_pattern(holes: list[Hole]) -> tuple[float, float] | None:
    """Return (side, diagonal) if the holes form a square, else None."""
    if len(holes) != 4:
        return None
    dists = sorted(math.hypot(a.x - b.x, a.y - b.y) for a, b in combinations(holes, 2))
    side, diag = sum(dists[:4]) / 4, sum(dists[4:]) / 2
    if max(dists[:4]) - min(dists[:4]) > 0.05 or abs(diag - side * math.sqrt(2)) > 0.05:
        return None
    return round(side, 3), round(diag, 3)


def footprints(pcb: str | Path) -> dict[str, dict]:
    board = sexpr.load(pcb)
    out = {}
    for fp in sexpr.children(board, "footprint"):
        ref = sexpr.prop(fp, "Reference")
        if ref:
            out[ref] = {"lib_id": str(fp[1]), "value": sexpr.prop(fp, "Value"), "layer": _layer(fp)}
    return out
