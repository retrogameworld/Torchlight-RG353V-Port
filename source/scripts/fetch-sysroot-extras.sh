#!/bin/bash
# Downloads Debian 10 (buster, glibc 2.28) arm64 dev packages SDL3 needs for KMSDRM/EGL/GLES/ALSA/udev
# and unpacks them into /opt/sysroot-extras. Run inside WSL Debian as root.
set -euo pipefail
MIRROR=http://archive.debian.org/debian
OUT=/opt/sysroot-extras
WORK=/root/sysroot-debs
PKGS="libdrm-dev libdrm2 libgbm-dev libgbm1 libasound2-dev libasound2 libudev-dev libudev1
      libdbus-1-dev libdbus-1-3 libegl-dev libegl1 libgles-dev libgles2 libglvnd0 libgl-dev libgl1 libglx0
      libglx-dev libgles1 libopengl0 libopengl-dev libglvnd-dev mesa-common-dev libegl1-mesa-dev libgles2-mesa-dev
      libpulse-dev libpulse0 libsamplerate0 libsamplerate0-dev"
mkdir -p "$WORK" "$OUT"
cd "$WORK"
[ -f Packages ] || { wget -q "$MIRROR/dists/buster/main/binary-arm64/Packages.xz" && xz -d Packages.xz; }
for p in $PKGS; do
  f=$(awk -v p="$p" '$1=="Package:"{cur=$2} $1=="Filename:" && cur==p {print $2; exit}' Packages)
  if [ -z "$f" ]; then echo "MISSING $p"; continue; fi
  deb=$(basename "$f")
  [ -f "$deb" ] || wget -q "$MIRROR/$f"
  dpkg-deb -x "$deb" "$OUT"
  echo "ok $p"
done
ls "$OUT/usr/include" | tr '\n' ' '; echo
echo EXTRAS_DONE
