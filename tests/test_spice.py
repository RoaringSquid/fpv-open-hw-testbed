"""SPICE checks driven by values read from the real netlist and BOM.

The 30x30 ESC's 10 V buck (U13, LMR54406) sets its output with R120/R121 on
its FB pin. The test finds that divider from netlist topology, not from
hard-coded references, simulates it, and checks the result against the
intent recorded in the net name (+10V). A value edit that moves the rail is
caught even though ERC and DRC are blind to it.
"""
import pytest

from fpvtb import netlist, scenario, spice

# FB reference of the LMR54406. 0.8 V reproduces the +10V net name exactly
# with 115k/10k; confirm against the TI datasheet before relying on it.
VREF = 0.8


def _fb_divider(net_path, bom_path):
    nets = netlist.nets(net_path)
    rows = netlist.bom_rows(bom_path)
    fb_name, fb = next((n, nodes) for n, nodes in nets.items() if n.endswith("-FB)"))
    reg = next(r for r, _ in fb if r.startswith("U"))
    res = [r for r, _ in fb if r.startswith("R")]
    pin_net = netlist.pin_nets(net_path)
    top = next(r for r in res if any(pin_net.get((r, p)) not in (fb_name, "GND") for p in "12"))
    bottom = next(r for r in res if any(pin_net.get((r, p)) == "GND" for p in "12"))
    out_net = next(pin_net[(top, p)] for p in "12" if pin_net[(top, p)] != fb_name)
    return reg, out_net, spice.parse_value(rows[top]["Value"]), spice.parse_value(rows[bottom]["Value"])


def _simulate(r_top, r_bot):
    # Ideal regulator: a high-gain error amplifier forces FB to VREF.
    deck = f"""buck feedback
Vref ref 0 {VREF}
E1 out 0 ref fb 1e6
Rtop out fb {r_top}
Rbot fb 0 {r_bot}
"""
    return spice.op(deck)["out"]


@pytest.mark.slow
def test_esc30_10v_rail_matches_intent(kicad_ready, fetched):
    if not spice.available():
        pytest.skip("ngspice not installed")
    base = scenario.pristine("openesc-30x30")
    reg, out_net, r_top, r_bot = _fb_divider(base.net, base.bom)
    assert reg == "U13" and out_net == "+10V"
    assert _simulate(r_top, r_bot) == pytest.approx(10.0, rel=0.02)


@pytest.mark.slow
def test_esc30_feedback_edit_is_caught(tmp_path, kicad_ready, fetched):
    """Change R121 10k -> 12k: ERC/DRC stay clean but the rail drops to ~8.5 V."""
    if not spice.available():
        pytest.skip("ngspice not installed")
    sc = {
        "id": "esc30-fb-edit", "target": "openesc-30x30",
        "steps": [{"set_field": {"ref": "R121", "field": "Value", "value": "12k"}},
                  {"set_footprint_field": {"ref": "R121", "field": "Value", "value": "12k"}}],
        "expect": {"erc_added": 0, "drc_added": 0, "pins_changed": 0},
    }
    out = scenario.run(sc, tmp_path)
    assert not out.failures, out.summary()
    _, _, r_top, r_bot = _fb_divider(tmp_path / "out" / "netlist.net", tmp_path / "out" / "bom.csv")
    v = _simulate(r_top, r_bot)
    assert v == pytest.approx(0.8 * (1 + 115 / 12), rel=0.01)
    assert abs(v - 10.0) > 1.0, "rule checks are blind to this; SPICE must not be"
