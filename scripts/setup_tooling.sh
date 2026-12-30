#!/usr/bin/env bash
# Install everything the test suite needs on Ubuntu 24.04 (also used by CI).
# KiCad 10 is not packaged for 24.04, so kicad-cli runs from the official
# Docker image unless a native KiCad 10 is on PATH. Re-runnable.
set -euo pipefail
cd "$(dirname "$0")/.."
SUDO=$([ "$(id -u)" = 0 ] && echo "" || echo sudo)

$SUDO apt-get update -qq
$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
  ngspice make git curl python3-venv
# Freerouting 2.5 needs Java 25
java -version 2>&1 | grep -q 'version "25' || \
  $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq openjdk-25-jre-headless

# Pinned KiCad 10.0.7 image (digest matches fpvtb/kicad.py)
if ! command -v kicad-cli >/dev/null || ! kicad-cli version | grep -q '^10\.'; then
  if ! docker info >/dev/null 2>&1; then
    echo "Docker daemon not running; start it (e.g. 'sudo dockerd &') and re-run" >&2
    exit 1
  fi
  docker pull -q "kicad/kicad:10.0@sha256:3224d1bf143185ecc1bd3a1082a36f37f0f4e59d707983a16515a845e3737fc6"
fi

mkdir -p .cache/toolchains
# AM32 builds with -Werror and fails on GCC 13; it pins xPack GCC 10.3.1.
if [ ! -x .cache/toolchains/xpack-arm-none-eabi-gcc-10.3.1-2.3/bin/arm-none-eabi-gcc ]; then
  curl -sSLf https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/download/v10.3.1-2.3/xpack-arm-none-eabi-gcc-10.3.1-2.3-linux-x64.tar.gz \
    | tar xz -C .cache/toolchains
fi
# Freerouting 2.5.0 needs Java 25 (class file 69).
[ -f .cache/toolchains/freerouting-2.5.0.jar ] || curl -sSLf -o .cache/toolchains/freerouting-2.5.0.jar \
  https://github.com/freerouting/freerouting/releases/download/v2.5.0/freerouting-2.5.0.jar

[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -e '.[dev]'
.venv/bin/python scripts/fetch_targets.py
echo "tooling ready: .venv/bin/pytest -m 'not slow' for the quick suite, .venv/bin/pytest for everything"
