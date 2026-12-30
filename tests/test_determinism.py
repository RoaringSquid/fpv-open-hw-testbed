"""KiCad's checks must be repeatable for the delta comparison to mean anything."""
import pytest

from fpvtb import kicad, scenario, targets


@pytest.mark.slow
@pytest.mark.parametrize("name", [b.name for b in targets.boards()])
def test_stable_violations_repeat(name, tmp_path, kicad_ready, fetched):
    base = scenario.pristine(name)
    stem = targets.board(name).project.stem  # 30x30 also ships a panel board
    pcb = next((targets.CACHE / "pristine").glob(f"{name}-*/hw/{stem}.kicad_pcb"))
    again = kicad.drc(pcb, tmp_path)
    assert again.added_since(base.drc) == []
    assert base.drc.added_since(again) == []
    # Everything outside UNSTABLE_TYPES must match item for item.
    assert again.stable().keys() == base.drc.stable().keys()
