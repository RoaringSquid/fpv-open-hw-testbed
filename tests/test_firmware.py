"""AM32 firmware for the OpenESC boards: it builds, it fits, and its target
definition agrees with the hardware."""
import pytest

from fpvtb import firmware, netlist, scenario, targets

AT32F421G8_FLASH = 64 * 1024
ESC_BOARDS = [b for b in targets.boards() if "am32_target" in b.spec.get("firmware", {})]


def _need_toolchain():
    if not (firmware.XPACK / "bin" / "arm-none-eabi-gcc").exists():
        pytest.skip("xPack arm-none-eabi-gcc 10.3.1 not installed (scripts/setup_tooling.sh)")
    if not firmware.am32_dir().exists():
        pytest.skip("AM32 not fetched")


@pytest.mark.slow
@pytest.mark.parametrize("b", ESC_BOARDS, ids=lambda b: b.name)
def test_am32_target_builds(b):
    _need_toolchain()
    binary = firmware.am32_build(b.spec["firmware"]["am32_target"])
    size = binary.stat().st_size
    assert 8 * 1024 < size < AT32F421G8_FLASH - 4 * 1024  # leave room for the bootloader


@pytest.mark.slow
def test_am32_mutation_is_caught(tmp_path):
    """A bad edit to the target block must fail the build, not slip through."""
    _need_toolchain()
    import shutil
    src = tmp_path / "am32"
    shutil.copytree(firmware.am32_dir(), src, ignore=shutil.ignore_patterns("obj", ".git"))
    th = src / "Inc" / "targets.h"
    th.write_text(th.read_text().replace('#define FILE_NAME "OPENESC_20_F421"',
                                         '#define FILE_NAME "OPENESC_20_F421"\n#define DEAD_TIME', 1))
    with pytest.raises(RuntimeError):
        firmware.am32_build("OPENESC_20_F421", src)


@pytest.mark.parametrize("b", ESC_BOARDS, ids=lambda b: b.name)
@pytest.mark.xfail(strict=True, reason="Known drift at the pinned commits: the boards carry an "
                   "INA186 current-sense amplifier but the AM32 targets set NO_CURRENT_SENSE. "
                   "When upstream enables it this test starts passing and strict xfail flags it.")
def test_current_sense_hardware_matches_firmware(b, kicad_ready, fetched):
    defines = firmware.am32_target_defines(b.spec["firmware"]["am32_target"])
    bom = netlist.bom_rows(scenario.pristine(b.name).bom)
    has_csa = any("INA186" in (r.get("MPN") or r.get("Value", "")) for r in bom.values())
    assert has_csa == ("NO_CURRENT_SENSE" not in defines)
