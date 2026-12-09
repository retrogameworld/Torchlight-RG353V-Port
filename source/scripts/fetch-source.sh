#!/bin/bash
# Fetches Torchlight Rekindled at the commit this port is built on (fc706d6, 2026-12-04) with its submodules
# (OGRE, ParticleUniverse) onto the Linux disk. Run in Linux / WSL2 as root.
set -euo pipefail
SRC=${TL_SRC:-/root/tl-src}
COMMIT=fc706d6
if [ ! -d "$SRC/.git" ]; then
  git clone https://github.com/GreenSwampDweller/torchlight-rekindled.git "$SRC"
fi
cd "$SRC"
git fetch -q origin
git checkout -q "$COMMIT"
git submodule update --init --jobs 2
git log -1 --format='rekindled %h %ci %s'
git submodule status
