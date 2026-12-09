#!/bin/bash
# Cross-builds Torchlight Rekindled for ArkOS (RG353V): the program, OGRE's shader library and the interface
# pack into source/dist/. Run in Linux (Debian 12/13 or WSL2) as root, after build-toolchain.sh,
# fetch-sysroot-extras.sh, tl-sysroot.sh and fetch-source.sh. Steps: Rekindled's own patches, this port's files
# (source/arkos/) and edits (arkos_mods.py, then mods/*.py in name order), OGRE (GLES2, static, the ArkOS EGL
# backend), then the engine. `build-tl.sh engine` skips OGRE once it is built.
set -euo pipefail
trap 'echo "TL_BUILD_FAILED at line $LINENO"' ERR
E="$(cd "$(dirname "$0")/.." && pwd)"   # source/
SRC=${TL_SRC:-/root/tl-src}              # the checkout (fetch-source.sh), on the Linux disk
TCF=$E/scripts/tl-arkos.cmake
OUT=${TL_OUT:-$E/dist}
log() { echo "[$(date +%T)] $*"; }
cd "$SRC"

log "project patches"
[ -f external/stb/stb_vorbis.c ] || python3 scripts/fetch_stb.py
# OGRE back to its pinned state first: the ArkOS edits touch files the project's patches do.
git -C external/ogre checkout -q -- .
# The engine's own files back to upstream too (arkos_mods.py edits them; the overlay's new files are untracked).
git checkout -q -- CMakeLists.txt src cmake
git -C external/ogre clean -fdq
python3 scripts/apply_patches.py

log "ArkOS overlay"
rm -rf "$SRC/src/platform/arkos"
cp -r "$E/arkos/." "$SRC/"
find "$SRC/src/platform/arkos" "$SRC/cmake/arkos.cmake" "$SRC/external/ogre/RenderSystems/GLSupport/src/EGL/ArkOS" \
     "$SRC/external/ogre/RenderSystems/GLSupport/include/EGL/ArkOS" -type f -exec sed -i 's/\r$//' {} +
python3 "$E/scripts/arkos_mods.py" "$SRC"
# The speed work: one edit script per work package (scripts/mods/<package>.py).
for m in "$E"/scripts/mods/[!_]*.py; do [ -e "$m" ] && PYTHONPATH="$E/scripts/mods" python3 "$m" "$SRC"; done

if [ "${1:-}" != "engine" ] || [ ! -d build-ogre-arkos/lib ]; then
  log "OGRE configure"
  cmake -S external/ogre -B build-ogre-arkos -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE="$TCF" -DCMAKE_BUILD_TYPE=Release \
    -DOGRE_EGL_ARKOS=ON \
    -DOGRE_BUILD_DEPENDENCIES=OFF -DOGRE_ENABLE_PRECOMPILED_HEADERS=OFF \
    -DOGRE_BUILD_SAMPLES=OFF -DOGRE_BUILD_TOOLS=OFF -DOGRE_BUILD_TESTS=OFF \
    -DOGRE_BUILD_PLUGIN_CG=OFF -DOGRE_BUILD_COMPONENT_PYTHON=OFF -DOGRE_BUILD_COMPONENT_CSHARP=OFF \
    -DOGRE_BUILD_COMPONENT_JAVA=OFF -DOGRE_BUILD_COMPONENT_BITES=OFF -DOGRE_CONFIG_THREADS=0 \
    -DOGRE_RESOURCEMANAGER_STRICT=0 -DOGRE_STATIC=ON -DBUILD_SHARED_LIBS=OFF \
    -DOGRE_BUILD_RENDERSYSTEM_GLES2=ON -DOGRE_BUILD_RENDERSYSTEM_GL=OFF \
    -DOGRE_BUILD_RENDERSYSTEM_GL3PLUS=OFF -DOGRE_BUILD_RENDERSYSTEM_VULKAN=OFF \
    -DOGRE_BUILD_RENDERSYSTEM_TINY=OFF \
    -DOGRE_BUILD_COMPONENT_RTSHADERSYSTEM=ON -DOGRE_BUILD_COMPONENT_OVERLAY=ON \
    -DOGRE_BUILD_COMPONENT_TERRAIN=OFF -DOGRE_BUILD_COMPONENT_PAGING=OFF \
    -DOGRE_BUILD_COMPONENT_VOLUME=OFF -DOGRE_BUILD_COMPONENT_PROPERTY=OFF \
    -DOGRE_BUILD_COMPONENT_MESHLODGENERATOR=OFF -DOGRE_BUILD_COMPONENT_OVERLAY_IMGUI=OFF \
    -DOGRE_BUILD_COMPONENT_BULLET=OFF \
    -DOGRE_BUILD_PLUGIN_STBI=ON -DOGRE_BUILD_PLUGIN_FREEIMAGE=OFF -DOGRE_BUILD_PLUGIN_ASSIMP=OFF \
    -DOGRE_BUILD_PLUGIN_DOT_SCENE=OFF -DOGRE_BUILD_PLUGIN_EXRCODEC=OFF -DOGRE_BUILD_PLUGIN_GLSLANG=OFF \
    -DOGRE_BUILD_PLUGIN_PFX=OFF -DOGRE_BUILD_PLUGIN_OCTREE=OFF -DOGRE_BUILD_PLUGIN_BSP=OFF \
    -DOGRE_BUILD_PLUGIN_PCZ=OFF \
    -DCMAKE_PROJECT_INCLUDE_BEFORE="$SRC/cmake/file_prefix_map.cmake" > /root/tl-ogre-configure-$(basename $SRC).log 2>&1 \
    || { tail -40 /root/tl-ogre-configure-$(basename $SRC).log; exit 1; }
  grep -E "OGRE_GLSUPPORT|GLES|EGL|X11|Freetype|Building" /root/tl-ogre-configure-$(basename $SRC).log | head -30 || true
  log "OGRE build"
  ninja -C build-ogre-arkos > /root/tl-ogre-ninja-$(basename $SRC).log 2>&1 || { grep -E "error|Error" /root/tl-ogre-ninja-$(basename $SRC).log | head -40; tail -20 /root/tl-ogre-ninja-$(basename $SRC).log; exit 1; }
  tail -2 /root/tl-ogre-ninja-$(basename $SRC).log
  ls build-ogre-arkos/lib
fi

log "engine configure"
cmake -S . -B build-arkos -G Ninja -DCMAKE_TOOLCHAIN_FILE="$TCF" -DCMAKE_BUILD_TYPE=Release \
  -DTL_ARKOS=ON -DTL_PYTHON=/usr/bin/python3 > /root/tl-configure-$(basename $SRC).log 2>&1 \
  || { tail -40 /root/tl-configure-$(basename $SRC).log; exit 1; }
grep -E "Torchlight|OGRE|ogre|warn" /root/tl-configure-$(basename $SRC).log | head -10 || true
log "engine build"
ninja -C build-arkos torchlight > /root/tl-ninja-$(basename $SRC).log 2>&1 || { grep -E "error" /root/tl-ninja-$(basename $SRC).log | head -50; tail -15 /root/tl-ninja-$(basename $SRC).log; exit 1; }
tail -2 /root/tl-ninja-$(basename $SRC).log

log "collect"
mkdir -p "$OUT"
TC=/opt/x-tools/aarch64-unknown-linux-gnu/bin/aarch64-unknown-linux-gnu
"$TC-strip" -o "$OUT/torchlight" build-arkos/torchlight
rm -rf "$OUT/RTShaderLib" "$OUT/ui_pack"
cp -r external/ogre/Media/RTShaderLib "$OUT/RTShaderLib"
cp -r external/ogre/Media/Main "$OUT/RTShaderLib/Main"
[ -d build-arkos/ui_pack ] && cp -r build-arkos/ui_pack "$OUT/ui_pack"
file "$OUT/torchlight"
echo "max GLIBC: $("$TC-objdump" -T "$OUT/torchlight" | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -1)"
"$TC-readelf" -d "$OUT/torchlight" | grep NEEDED
ls -la "$OUT"
echo TL_BUILD_DONE
