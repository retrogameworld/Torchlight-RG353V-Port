#!/bin/bash
# The sysroot for the ArkOS build, /opt/tl-sysroot: the cross toolchain's glibc 2.30 sysroot, Debian 10's arm64
# dev files for EGL, GLES, DRM and ALSA (fetch-sysroot-extras.sh -> /opt/sysroot-extras), and what Torchlight
# Rekindled needs on top: FreeType and zlib (Debian 10, the versions ArkOS ships) and SDL2's headers (Debian
# 12's 2.26). The program links the device's own libSDL2-2.0.so.0 (2.30 on ArkOS, ABI-compatible and newer):
# copy it from the handheld (/usr/lib/aarch64-linux-gnu/libSDL2-2.0.so.0) and give its path as TL_DEVICE_SDL.
# Also Pillow, for the engine's interface-pack build. Run in Linux / WSL2 as root, after build-toolchain.sh and
# fetch-sysroot-extras.sh.
set -euo pipefail
TC=/opt/x-tools/aarch64-unknown-linux-gnu
SR=/opt/tl-sysroot
WORK=/root/tl-debs
DEVICE_SDL="${TL_DEVICE_SDL:?give the path of libSDL2-2.0.so.0 copied from the handheld as TL_DEVICE_SDL}"
mkdir -p "$WORK"
cd "$WORK"

python3 -c 'import PIL' 2>/dev/null || { apt-get -qq update && apt-get -qq install -y python3-pil > /dev/null; }
python3 -c 'import PIL; print("pillow", PIL.__version__)'

# The toolchain's glibc 2.30 + Debian 10's arm64 headers; Debian's own glibc copies dropped so only 2.30 links.
if [ ! -f "$SR/.base" ]; then
  rm -rf "$SR"
  cp -a "$TC/aarch64-unknown-linux-gnu/sysroot" "$SR"
  chmod -R u+w "$SR"
  cp -a /opt/sysroot-extras/. "$SR/"
  rm -f "$SR"/lib/aarch64-linux-gnu/libc.so* "$SR"/lib/aarch64-linux-gnu/libpthread* \
        "$SR"/lib/aarch64-linux-gnu/libm.so* "$SR"/lib/aarch64-linux-gnu/libdl* \
        "$SR"/lib/aarch64-linux-gnu/ld-* "$SR"/lib/aarch64-linux-gnu/librt*
  find "$SR" -type l | while read -r l; do
    t=$(readlink "$l"); case "$t" in /*) ln -sfn "$SR$t" "$l";; esac
  done
  touch "$SR/.base"
fi

fetch() { # <mirror> <dist> <pkg...>
  local mirror=$1 dist=$2; shift 2
  local idx="Packages-$dist"
  [ -f "$idx" ] || { wget -q -O "$idx.xz" "$mirror/dists/$dist/main/binary-arm64/Packages.xz" && xz -d "$idx.xz"; }
  for p in "$@"; do
    local f
    f=$(awk -v p="$p" '$1=="Package:"{cur=$2} $1=="Filename:" && cur==p {print $2; exit}' "$idx")
    [ -n "$f" ] || { echo "MISSING $p"; exit 1; }
    [ -f "$(basename "$f")" ] || wget -q "$mirror/$f"
    dpkg-deb -x "$(basename "$f")" "$SR"
    echo "ok $p ($dist)"
  done
}
fetch http://archive.debian.org/debian buster libfreetype6-dev libfreetype6 zlib1g-dev zlib1g libpng16-16 libpng-dev
# SDL2 headers only: unpack aside and copy include/SDL2.
mkdir -p sdl2
if [ ! -d sdl2/usr/include/SDL2 ]; then
  idx=Packages-bookworm
  [ -f "$idx" ] || { wget -q -O "$idx.xz" http://deb.debian.org/debian/dists/bookworm/main/binary-arm64/Packages.xz && xz -d "$idx.xz"; }
  f=$(awk '$1=="Package:"{cur=$2} $1=="Filename:" && cur=="libsdl2-dev" {print $2; exit}' "$idx")
  wget -q "http://deb.debian.org/debian/$f"
  dpkg-deb -x "$(basename "$f")" sdl2
fi
rm -rf "$SR/usr/include/SDL2"
cp -a sdl2/usr/include/SDL2 "$SR/usr/include/"
# The arch-specific SDL_config lives under include/aarch64-linux-gnu/SDL2 in Debian 12.
if [ -d sdl2/usr/include/aarch64-linux-gnu/SDL2 ]; then
  mkdir -p "$SR/usr/include/aarch64-linux-gnu"
  rm -rf "$SR/usr/include/aarch64-linux-gnu/SDL2"
  cp -a sdl2/usr/include/aarch64-linux-gnu/SDL2 "$SR/usr/include/aarch64-linux-gnu/"
fi
# Debian's SDL_config.h includes <SDL2/_real_SDL_config.h> from its multiarch folder; this toolchain
# has no multiarch include path, so the file goes beside the others.
cp -f sdl2/usr/include/aarch64-linux-gnu/SDL2/_real_SDL_config.h "$SR/usr/include/SDL2/"
# The device's own libSDL2.
install -m 644 "$DEVICE_SDL" "$SR/usr/lib/aarch64-linux-gnu/libSDL2-2.0.so.0"
ln -sfn libSDL2-2.0.so.0 "$SR/usr/lib/aarch64-linux-gnu/libSDL2.so"

# Absolute symlinks from the new packages, made relative to the sysroot.
find "$SR" -type l | while read -r l; do
  t=$(readlink "$l"); case "$t" in /opt/*) ;; /*) ln -sfn "$SR$t" "$l";; esac
done
ls -la "$SR/usr/lib/aarch64-linux-gnu/" | grep -E "libfreetype|libz\.|libpng16|libSDL2"
ls "$SR/usr/include" | grep -E "SDL2|freetype|zlib"
echo SYSROOT_DONE
