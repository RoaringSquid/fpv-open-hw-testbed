"""Fabrication exports are complete for every board."""
import re

import pytest

from fpvtb import kicad, targets


def _copper_layers(pcb) -> int:
    text = pcb.read_text()
    layers = re.search(r"\(layers\n(.*?)\n\t\)", text, re.S).group(1)
    return len(re.findall(r'"[A-Za-z0-9]+\.Cu"\s+signal|"[A-Za-z0-9]+\.Cu"\s+power|"[A-Za-z0-9]+\.Cu"\s+mixed', layers))


@pytest.mark.slow
@pytest.mark.parametrize("name", [b.name for b in targets.boards()])
def test_fab_exports(name, tmp_path, kicad_ready, fetched):
    b = targets.board(name)
    pcb = b.project.with_suffix(".kicad_pcb")
    out = kicad.export_fab(pcb, tmp_path)
    n_cu = _copper_layers(pcb)
    cu_gerbers = [g for g in out["gerber"] if re.search(r"_Cu\.g|\.g[tb]l$|\.g\d+$", g.name)]
    assert len(cu_gerbers) == n_cu, (n_cu, [g.name for g in out["gerber"]])
    assert out["drill"], "no drill file"
    pos = out["pos"][0].read_text().splitlines()
    assert len(pos) > 10 and pos[0].startswith("Ref")
    assert out["step"] and out["step"][0].stat().st_size > 100_000
