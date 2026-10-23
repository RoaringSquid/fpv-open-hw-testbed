"""Every scenario in scenarios/*.yaml, run against a copy of its board."""
import pytest

from fpvtb import scenario

ALL = scenario.load_all()


@pytest.mark.slow
@pytest.mark.parametrize("sc", ALL, ids=[s["id"] for s in ALL])
def test_scenario(sc, tmp_path, kicad_ready, fetched):
    outcome = scenario.run(sc, tmp_path)
    assert not outcome.failures, outcome.summary()


def test_scenarios_are_well_formed():
    ids = [s["id"] for s in ALL]
    assert len(ids) == len(set(ids)), "duplicate scenario ids"
    for s in ALL:
        assert {"id", "target", "component", "tier", "description", "expect"} <= s.keys(), s["_file"]
        assert s["tier"] in {"control", "negative-control", "high", "medium", "low"}, s["_file"]
        if s["tier"] in {"high", "medium", "low"} and s["expect"].get("drc_added") == 0:
            # a change that passes every rule check still needs a human somewhere
            assert s.get("human_review"), f"{s['_file']}: clean-pass scenarios must list human_review items"
