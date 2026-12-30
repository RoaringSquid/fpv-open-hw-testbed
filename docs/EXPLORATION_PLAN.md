# Exploration plan: agentic validation of open FPV hardware

**Goal.** Build a test bed where an agent can change one component of an open
FPV design (a part, a pin, a value, a mount) and a deterministic pipeline says
what that change did: new ERC/DRC violations, netlist and BOM deltas, firmware
that still builds and still matches the board, mechanical fit, and simple
circuit behaviour. Everything the pipeline cannot judge is written down as a
human-review item rather than silently passed.

**Scope.** Software validation only. No fabrication, no flashing, no bench or
flight testing. Upstream designs are fetched at pinned commits, never
vendored, and any modified design we publish follows its licence
(CERN-OHL-S-2.0 for the incutec boards, GPL-3.0 for firmware).

## Principles

1. **Judge the delta, not the board.** None of the three open boards is
   ERC/DRC clean upstream (see [FINDINGS.md](FINDINGS.md)). Every check
   compares a changed copy with the pristine design in the same pinned
   environment, so a test answers "what did this change add?".
2. **Every positive scenario has a negative twin.** A harness that never
   fails proves nothing. Each class of change ships with a control that
   breaks the board on purpose and must be caught.
3. **Green is not correct.** Field-only part swaps pass every rule check. A
   scenario that passes cleanly must list `human_review` items (datasheet
   pinout, ratings, firmware resources). The suite enforces this.
4. **Pin everything.** Upstream commits in `targets.yaml`, KiCad by image
   digest, GCC by xPack version, Freerouting by jar version.
5. **Measure, don't trust.** Code-CAD output is re-imported and measured;
   SPICE inputs are read from the real netlist and BOM, not typed in.

## Targets

| Layer | Target | Why | Licence |
|---|---|---|---|
| FC hardware | incutec OpenFC-Lite (RP2354B, 6-layer, KiCad 10) | Only OSHWA-certified FPV FC with full KiCad source | CERN-OHL-S-2.0 |
| ESC hardware | incutec OpenESC 20x20 and 30x30 (4x AT32F421, KiCad 9 files opened in 10) | Matching open 4-in-1 ESCs with candid design notes | CERN-OHL-S-2.0 |
| ESC firmware | AM32 targets `OPENESC_20_F421`, `OPENESC_30_F421` | Upstream targets for the same boards | GPL-3.0 |
| FC firmware | Betaflight (RP2350 platform), betaflight/config | The OpenFC runs Betaflight; config.h files are the industry pin map | GPL-3.0 |
| Later | ArduPilot `hwdef.dat`, INAV targets, PX4 boards, VimDrones AM32 dev board, Open-ESPilot, DroneController F411 | Broaden components and MCU families | various |

## Phases

### Phase 0: tooling and baselines (done in this PR)

- KiCad 10.0.7 (`kicad-cli` via pinned Docker image), ngspice 42, SKiDL 3.0,
  build123d 0.13, Freerouting 2.5.0 (Java 25), xPack GCC 10.3.1, pytest.
- `scripts/setup_tooling.sh` installs it all; `scripts/fetch_targets.py`
  clones targets at pinned commits.
- Baseline ERC/DRC for all three boards; determinism check (found one
  unstable DRC rule, now excluded from gating).

Exit: `pytest` green on a fresh Ubuntu 24.04 machine and in CI.

### Phase 1: component-change scenarios (started: 10 scenarios)

Grow `scenarios/*.yaml` to cover every component class on the boards. For
each class: one legitimate change, one negative control, and the human-review
list. Target list:

| Component class | Board | Positive scenario | Negative control | Status |
|---|---|---|---|---|
| IMU | OpenFC | BMI270 to ICM-42688-P, sch + PCB synced | same swap, schematic only (parity must fire) | done |
| LDO | OpenFC | LP5912-3.3 to TLV75533P | (pinout mismatch needs symbol edit, see phase 2) | done (positive) |
| MCU pin map | OpenFC | UART1 TX/RX swap: netlist diff = exactly 2 MCU pins | parity + net_conflict must fire | done |
| Routing | OpenFC | (phase 3) | longest SPI clock segment cut must give unconnected_items | done (negative) |
| Placement | OpenFC | (phase 3) | IMU nudged 0.6 mm must give shorts/clearance | done (negative) |
| Gate resistors | OpenESC 30 | 15R to 10R on all 4 channels | | done |
| Power MOSFETs | OpenESC 20 | DOY180N03T to SP40N01GHNK on all channels | | done |
| Current shunts | OpenESC 30 | 0.2 to 0.5 mOhm | | done |
| Buck feedback | OpenESC 30 | R121 edit caught by SPICE, not by ERC/DRC | | done (test_spice) |
| Bucks (LMR51635, LMR54406) | both | swap to pin-compatible part | wrong-voltage divider | todo |
| Connectors (JST-SH) | OpenFC | 6-pin VTX connector pin order change | pin order change without firmware update | todo |
| Crystal / clock | OpenFC | load-cap value change with computed CL check | | todo |
| TVS / input protection | OpenESC 30 | higher-clamp TVS for 8S (upstream failure mode) | | todo |
| Gate driver (NSG2065Q) | OpenESC | alternate driver | | todo |
| microSD, OSD front end | OpenFC | | | todo |

Exit: at least one positive and one negative scenario per component class on
each board; all green in CI.

### Phase 2: symbol and footprint changes, not just fields

Field edits leave pins untouched. Real swaps change symbols and land patterns.

- Add `swap_symbol` and `swap_footprint` operations (text-level, with library
  symbols embedded in the sheet), then sync schematic to PCB headlessly. The
  KiCad 10 IPC API is GUI-only for PCB and absent for schematics, so this
  needs either `pcbnew` SWIG in the container or direct file edits.
- Pin-function check: compare every pin of the old and new part by function
  name (VIN/VOUT/GND/EN/PG) using a small pin knowledge base per part, the
  approach PCBSchemaGen found decisive. This is the check that catches the
  LP5912 to TLV755P class of mistakes.
- Evaluate KiCad MCP servers (lamaalrajih/kicad-mcp for read/analysis;
  mixelpixx KiCAD-MCP-Server or its Konnect rewrite for edits) against the
  same scenarios. Pin versions, sandbox write access, and compare their
  results with this harness, which stays the source of truth.

Exit: 3+ footprint-changing swaps validated end to end, including one that a
pin-function check correctly rejects.

### Phase 3: routing and layout (medium tier)

- Make the Freerouting round trip usable: restrict the DSN to the ripped-up
  nets (others fixed), carry net-class widths and clearances into the DSN,
  and gate on "no unconnected items added, no clearance errors added".
  Current state: `scripts/reroute_nets.py` works mechanically but the router
  also attacks zone-connected nets and adds ~150 DRC errors on OpenFC-Lite.
- Board outline and mount-pattern edits with re-measurement.
- Render top/bottom SVGs of before/after for a human glance in each PR.

Exit: re-routing two low-speed nets on OpenFC-Lite adds zero DRC errors.

### Phase 4: firmware coupling

- Betaflight: build an RP2350 target in CI (needs pico-sdk submodule and
  picotool). Find or reconstruct the `OPENFC_LITE_RP2350B` target source:
  only a prebuilt `.uf2` ships in the OpenFC repo, and the target is not in
  betaflight/betaflight or betaflight/config at the pinned commits.
- Cross-check board netlist against firmware pin maps: every motor, UART,
  SPI and ADC resource in the target must land on the MCU pin the schematic
  says. Then the UART-swap scenario must also fail this check.
- AM32: resolve the current-sense drift (boards carry INA186, targets set
  `NO_CURRENT_SENSE`); add AM32 SITL (`sitlmakefile.mk`) for behavioural
  tests; build the target after hardware-affecting scenario edits.
- Parse betaflight/config `config.h` files into a pin-map dataset (the
  "public pin map of the industry") for derived-board work.

Exit: a pin remap in the schematic without the matching firmware edit fails
CI; with it, CI passes and the target builds.

### Phase 5: physics checks as agent tools

- SPICE beyond dividers: gate-drive RC with driver and MOSFET models,
  current-sense chain gain and filter corner (INA186 + RC), LDO stability
  with ESR. Inputs read from the netlist and BOM, as in `test_spice.py`.
- Simple thermal estimates (shunt and MOSFET dissipation vs rating) as
  assertions that turn human-review items into checks where possible.
- Evaluate openEMS / gerber2ems on one controlled-impedance or RF-adjacent
  net (USB D+/D-) as a stretch goal.

### Phase 6: agent loop and reporting

- A single `fpvtb check <scenario>` CLI and a JSON report per run.
- A CLAUDE.md/AGENTS.md workflow: propose change as a scenario, run it, read
  the delta, fix, repeat, then hand the human-review list to a person.
- Small FPV-specific dataset of (change, expected delta, human verdict) from
  the scenarios, for measuring agents over time.

## Human gates (never automated here)

Datasheet pinout and alternate-function confirmation, power-stage and
gate-loop layout, IMU placement, RF/USB/crystal sections, stackup and
impedance, anything that needs a powered board. The suite records these per
scenario; it does not sign them off.

## Risks and open questions

- KiCad 10 schematic automation is limited until the KiCad 11 IPC API.
- KiCad MCP servers are young and single-maintainer; treat them as clients
  of this harness, not replacements for it.
- Upstream boards move; bumping a pinned commit can change baselines.
  Re-run the suite on every bump and record new findings.
- Freerouting on dense 6-layer boards is slow (minutes) and memory hungry;
  keep router tests opt-in.
