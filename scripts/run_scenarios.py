#!/usr/bin/env python3
"""Run scenarios outside pytest and print a summary table. Usage:
    scripts/run_scenarios.py [scenario-id ...]"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fpvtb import scenario  # noqa: E402


def main(ids: list[str]) -> int:
    bad = 0
    for sc in scenario.load_all():
        if ids and sc["id"] not in ids:
            continue
        try:
            o = scenario.run(sc, Path(tempfile.mkdtemp(prefix=sc["id"] + "-")))
        except Exception as e:  # report and keep going
            bad += 1
            print(f"ERROR {sc['id']}: {e}")
            continue
        status = "PASS" if not o.failures else "FAIL"
        bad += bool(o.failures)
        print(f"{status} {sc['id']}")
        print("   " + json.dumps(o.summary())[:600])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
