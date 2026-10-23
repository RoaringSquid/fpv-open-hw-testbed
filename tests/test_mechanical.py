"""Mechanical checks: mounting patterns read from the boards, and a
build123d-generated stack spacer that has to fit them."""
import math

import pytest

from fpvtb import board, targets


@pytest.mark.parametrize("name", [b.name for b in targets.boards()])
def test_mount_pattern_matches_spec(name, fetched):
    b = targets.board(name)
    holes = board.mounting_holes(b.project.with_suffix(".kicad_pcb"))
    pattern = board.mount_pattern(holes)
    assert pattern is not None, f"no square 4-hole pattern found: {holes}"
    assert pattern[0] == pytest.approx(b.spec["mount_pattern_mm"], abs=0.05)


def test_stack_compatibility(fetched):
    """FC and ESC stack only when their patterns match: OpenFC-Lite (30.5)
    goes on OpenESC-30x30, not on OpenESC-20x20."""
    def side(n):
        return board.mount_pattern(board.mounting_holes(targets.board(n).project.with_suffix(".kicad_pcb")))[0]

    assert side("openfc-lite") == pytest.approx(side("openesc-30x30"), abs=0.05)
    assert side("openfc-lite") != pytest.approx(side("openesc-20x20"), abs=0.05)


def _spacer(pattern: float, hole_d: float, thickness: float = 3.0):
    from build123d import Box, Cylinder, Locations

    size = pattern + 8
    plate = Box(size, size, thickness)
    h = pattern / 2
    with Locations((h, h), (h, -h), (-h, h), (-h, -h)):
        holes = Cylinder(hole_d / 2, thickness)
    return plate - holes


def test_spacer_step_roundtrip(tmp_path, fetched):
    """Generate a 30.5 mm spacer, export STEP, re-import it and measure the
    holes: a code-CAD change is only trusted after it is measured."""
    from build123d import GeomType, export_step, import_step

    b = targets.board("openfc-lite")
    holes = board.mounting_holes(b.project.with_suffix(".kicad_pcb"))
    pattern = board.mount_pattern(holes)[0]
    part = _spacer(pattern, hole_d=3.2)
    path = tmp_path / "spacer.step"
    export_step(part, str(path))
    back = import_step(str(path))
    cyl = [f for f in back.faces() if f.geom_type == GeomType.CYLINDER]
    centres = sorted({(round(f.center().X, 2), round(f.center().Y, 2)) for f in cyl})
    assert len(centres) == 4
    xs = sorted({c[0] for c in centres})
    assert xs[1] - xs[0] == pytest.approx(pattern, abs=0.01)
    # M3 clearance: every hole must clear a 3.0 mm screw
    radii = {round(f.radius, 3) for f in cyl}
    assert all(2 * r > 3.0 for r in radii)
    assert back.volume == pytest.approx((pattern + 8) ** 2 * 3 - 4 * math.pi * 1.6**2 * 3, rel=1e-3)
