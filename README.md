# FPV open hardware testbed

End-to-end, software-only validation of changes to open-source FPV drone
hardware. An agent (or a person) proposes a component change as a small
YAML scenario; the harness applies it to a copy of the upstream KiCad
project and reports exactly what it changed: new ERC/DRC violations,
netlist and BOM deltas, firmware build and pin-map agreement, mechanical fit
and simple SPICE behaviour.

Targets today: incutec **OpenFC-Lite** and **OpenESC 20x20 / 30x30**
(CERN-OHL-S-2.0, OSHWA-certified line), **AM32** and **Betaflight**.

- Plan: [docs/EXPLORATION_PLAN.md](docs/EXPLORATION_PLAN.md)
- What we found so far: [docs/FINDINGS.md](docs/FINDINGS.md)
- Rules for agents working here: [AGENTS.md](AGENTS.md)

## Quick start (Ubuntu 24.04)

```sh
scripts/setup_tooling.sh          # apt deps, KiCad 10 image, xPack GCC, Freerouting, venv, upstream repos
.venv/bin/pytest -m "not slow"    # seconds: tooling, mechanical, scenario schema
.venv/bin/pytest                  # ~5 min: all scenarios, exports, firmware, SPICE
scripts/run_scenarios.py openfc-uart1-txrx-swap   # one scenario, with a summary
```

## How a scenario works

```yaml
id: openfc-imu-swap-icm42688
target: openfc-lite
component: IMU (U9)
tier: high                 # feasibility tier, or control / negative-control
steps:
  - set_field: {ref: U9, field: Value, value: ICM-42688-P}
  - set_footprint_field: {ref: U9, field: Value, value: ICM-42688-P}
expect:
  erc_added: 0             # new violations vs the pristine board
  drc_added: 0
  bom_changed: {U9: [Value]}
  pins_changed: 0          # no (ref, pin) moved to another net
human_review:
  - Pad 9 is INT2 on BMI270 but CLKIN on ICM-42688-P ...
```

Operations: `set_field`, `set_footprint_field`, `set_fields_where` (all
instances of a multi-channel sheet), `swap_labels`, `move_footprint`,
`delete_segments`. Edits are text-level, so the diff of a changed board is
the change and nothing else.

## Layout

```
targets.yaml        upstream repos at pinned commits (never vendored)
scenarios/          one YAML per change scenario
fpvtb/              harness: kicad-cli runner, edits, netlist/BOM diff, SPICE, firmware, geometry
tests/              pytest suite (tooling, scenarios, determinism, exports, firmware, mechanical, SPICE)
scripts/            setup, fetch, scenario runner, Freerouting round trip
docs/               plan and findings
```

## Licences

The harness code is MIT. It downloads, but does not redistribute, upstream
designs and firmware. Their licences (CERN-OHL-S-2.0, GPL-3.0) apply to them
and to any modified design or firmware you publish from them.
