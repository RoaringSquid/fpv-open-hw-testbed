# Agent rules for this repo

1. **Never edit `.cache/targets/`.** Scenarios copy a board into a temp dir.
   Pristine checkouts are the baseline every result is measured against.
2. **Express a change as a scenario** in `scenarios/`, run
   `scripts/run_scenarios.py <id>`, read the delta, iterate. Add a new
   operation to `fpvtb/mutate.py` only if no existing one fits, and make it
   raise when its target is not found.
3. **Every new kind of change gets a negative control** that breaks the
   board on purpose and must be caught.
4. **A clean pass is not approval.** Fill `human_review` with what the
   checks cannot see: datasheet pinout and alternate functions, ratings,
   firmware resources, layout-sensitive sections. Do not invent part
   numbers; use `TBD` for distributor codes you have not confirmed.
5. **Do not loosen an expectation to make a test pass** without writing why
   in the scenario's `notes` and in `docs/FINDINGS.md`.
6. **Pin versions.** Bumping a commit in `targets.yaml`, the KiCad image or
   a toolchain is its own change, with the suite re-run and findings updated.
7. **Licences:** the incutec boards are CERN-OHL-S-2.0 and the firmware is
   GPL-3.0. Do not commit copies of upstream design files. A published
   modified board must ship its full source under CERN-OHL-S.
8. **Scope:** software validation only. Nothing here is a substitute for
   bench or flight testing, and nothing here flashes or powers hardware.
