"""Access to the pinned upstream targets listed in targets.yaml."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache"


def java25() -> str | None:
    """A Java 25+ runtime for Freerouting 2.5, or None."""
    import os
    import subprocess
    for java in (os.environ.get("JAVA25"), "/usr/lib/jvm/java-25-openjdk-amd64/bin/java", "java"):
        if not java or not shutil.which(java):
            continue
        out = subprocess.run([java, "-version"], capture_output=True, text=True).stderr
        if any(f'version "{v}' in out for v in range(25, 40)):
            return java
    return None


def load() -> dict:
    return yaml.safe_load((ROOT / "targets.yaml").read_text())


@dataclass
class Board:
    name: str
    spec: dict

    @property
    def src(self) -> Path:
        return CACHE / "targets" / self.name

    @property
    def project(self) -> Path:
        return self.src / self.spec["project"]

    def available(self) -> bool:
        return self.project.exists()

    def copy_to(self, dest: Path) -> Path:
        """Copy the project directory so scenarios never touch the pristine
        checkout. Returns the path of the copied .kicad_pro."""
        hw = self.project.parent
        shutil.copytree(hw, dest, ignore=shutil.ignore_patterns("*.3dshapes", "*-backups", "fp-info-cache"),
                        symlinks=True)
        # libraries one level up (e.g. shared KiCad-Library checkouts) are not
        # needed for ERC/DRC because symbols and footprints are embedded.
        return dest / self.project.name


def board(name: str) -> Board:
    return Board(name, load()["hardware"][name])


def boards() -> list[Board]:
    return [Board(n, s) for n, s in load()["hardware"].items()]
