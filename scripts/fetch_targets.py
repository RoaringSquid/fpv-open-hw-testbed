#!/usr/bin/env python3
"""Clone every repo in targets.yaml at its pinned commit into .cache/targets/."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "targets"


def fetch(name: str, repo: str, commit: str) -> Path:
    dest = CACHE / name
    if not (dest / ".git").exists():
        dest.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "-q", str(dest)], check=True)
        subprocess.run(["git", "-C", str(dest), "remote", "add", "origin", repo], check=True)
    head = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head != commit:
        subprocess.run(["git", "-C", str(dest), "fetch", "-q", "--depth", "1", "origin", commit], check=True)
        subprocess.run(["git", "-C", str(dest), "checkout", "-q", "--force", commit], check=True)
    # Pristine tree every run: scenarios work on copies, but be safe.
    subprocess.run(["git", "-C", str(dest), "clean", "-qfdx", "-e", "obj/"], check=True)
    subprocess.run(["git", "-C", str(dest), "checkout", "-q", "--", "."], check=True)
    return dest


def main(argv: list[str]) -> int:
    targets = yaml.safe_load((ROOT / "targets.yaml").read_text())
    wanted = set(argv)
    for group in ("hardware", "firmware"):
        for name, t in targets[group].items():
            if wanted and name not in wanted:
                continue
            print(f"{name}: {fetch(name, t['repo'], t['commit'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
