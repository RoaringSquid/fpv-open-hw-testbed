# Findings so far

Environment: KiCad 10.0.7 (Docker `kicad/kicad:10.0`, digest in
`fpvtb/kicad.py`), upstream commits in `targets.yaml`, October 2026. These
are observations for a human to judge, not verdicts on the designs.

## Upstream baselines are not clean

| Board | ERC errors | ERC warnings | DRC errors | DRC warnings (approx.) |
|---|---|---|---|---|
| OpenFC-Lite | 9 (8 power_pin_not_driven, 1 pin_not_driven) | 563 | 5 (4 hole_clearance, 1 clearance) | 113 |
| OpenESC 20x20 | 28 (24 pin_not_driven, 3 power_pin_not_driven, 1 pin_to_pin) | 415 | 0 | ~516 |
| OpenESC 30x30 | 28 (same pattern) | 436 | 0 | ~245 |

Many warnings are environment noise (the Docker image has no global symbol
and footprint library tables, so "library not found" warnings appear) and
would differ on a designer's machine. This is why every check is relative to
the pristine board.

**Worth a human look:** OpenFC-Lite's four `hole_clearance` errors report
+3.3V tracks at 0.0 mm from the USB-C connector's NPTH locating holes.

## KiCad DRC is not fully deterministic

Three runs of the same OpenESC 20x20 board reported 69, 91 and 94
`solder_mask_bridge` items. All other rule types repeat exactly
(`tests/test_determinism.py`). `solder_mask_bridge` is reported but excluded
from pass/fail.

## Hardware and firmware disagree on current sensing

Both OpenESC boards carry an INA186A3 current-sense amplifier, but the AM32
targets `OPENESC_20_F421` and `OPENESC_30_F421` set `NO_CURRENT_SENSE` (and
`NO_VOLTAGE_SENSE`). This may be deliberate while the 30x30 current-sense
offset issue in upstream AGENTS.md is unresolved. Tracked by a strict xfail
in `tests/test_firmware.py` that flips when upstream changes.

## Rule checks miss what you would expect them to miss

- **Crossed UART:** swapping UART1 TX/RX at the MCU gives two ERC
  *warnings* (pin_to_pin) and no ERC error. Netlist diff and DRC parity
  catch it.
- **Cut power track:** deleting a +3.3V segment on OpenFC-Lite produced no
  DRC change, because a copper zone also carries the rail. Negative controls
  now cut the longest segment on a track-only signal net.
- **Value edits:** changing the 30x30's buck feedback resistor R121 from 10k
  to 12k moves the "+10V" rail to about 8.5 V with ERC and DRC clean. The
  SPICE test catches it, with the FB reference assumed at 0.8 V (consistent
  with 115k/10k giving exactly 10.0 V; confirm against the LMR54406 datasheet).

## Tooling notes

- KiCad 10 is not packaged for Ubuntu 24.04 (apt has 7.0.11; the KiCad PPA
  is not reachable from this environment). The official Docker image works
  headless, including `pcbnew` Python.
- `kicad-cli` in 10.0 has no Specctra DSN export; use `pcbnew.ExportSpecctraDSN`.
- AM32 fails to build with Ubuntu's GCC 13 (`-Werror`); xPack GCC 10.3.1,
  the version AM32's makefiles expect, builds both OpenESC targets
  (27,648-byte binaries).
- Freerouting 2.5.0 requires Java 25. On OpenFC-Lite with two small nets
  ripped up it saw 83 unrouted nets (zone nets included), ran 4.6 minutes
  for 3 passes, left 40 unrouted, and the import added 63 clearance, 31
  track-width, 29 hole-clearance and 25 connection-width DRC errors.
- The OpenFC-Lite Betaflight target `OPENFC_LITE_RP2350B` is not in
  betaflight/betaflight or betaflight/config at the pinned commits; the
  OpenFC repo ships only prebuilt `.uf2` files.
