#!/bin/bash
# Packs the release zip players download: dist/Torchlight_RG353V_<version>.zip at the repository's top, to be
# unzipped straight into a ports folder:
#   Torchlight.sh            the launcher
#   torchlight/              the program, OGRE's shader library, the interface pack, the first-start setup,
#                            the updater, the default settings, readme, licences, VERSION
#   images/Torchlight.png    the picture for EmulationStation's game list
# No game files: the player copies their own pak.zip and music/ into torchlight/.
# Needs source/dist from scripts/build-tl.sh. The version is port/torchlight/VERSION.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
TOP="$(cd "$HERE/.." && pwd)"
DIST="$HERE/dist"
VERSION=$(tr -d '\r\n' < "$HERE/port/torchlight/VERSION")
[ -f "$DIST/torchlight" ] || { echo "no source/dist/torchlight: build first (scripts/build-tl.sh)"; exit 1; }
grep -q "^## $VERSION " "$TOP/CHANGELOG.md" || { echo "CHANGELOG.md has no $VERSION section"; exit 1; }

STAGE=$(mktemp -d)
mkdir -p "$STAGE/torchlight" "$STAGE/images"
cp "$HERE/port/Torchlight.sh" "$STAGE/"
cp -r "$HERE/port/torchlight/." "$STAGE/torchlight/"
cp -r "$DIST/torchlight" "$DIST/RTShaderLib" "$DIST/ui_pack" "$STAGE/torchlight/"
cp "$TOP/docs/Torchlight.png" "$STAGE/images/Torchlight.png"
find "$STAGE" -name '*.sh' -o -name '*.py' -o -name '*.txt' -o -name '*.md' | while read -r f; do sed -i 's/\r$//' "$f"; done

mkdir -p "$TOP/dist"
ZIP="$TOP/dist/Torchlight_RG353V_$VERSION.zip"
rm -f "$ZIP"
PY=""; for p in python3 python; do "$p" -c "import zipfile" >/dev/null 2>&1 && { PY=$p; break; }; done
[ -n "$PY" ] || { echo "no working python"; exit 1; }
(cd "$STAGE" && "$PY" - "$ZIP" <<'PY'
import os, sys, zipfile, stat
out = sys.argv[1]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for root, dirs, files in os.walk("."):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(root, name)[2:].replace(os.sep, "/")
            info = zipfile.ZipInfo.from_file(path, path)
            mode = 0o755 if name.endswith(".sh") or name == "torchlight" else 0o644
            info.create_system = 3  # (Unix: unzip applies the permissions)
            info.external_attr = (stat.S_IFREG | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(path, "rb") as f:
                z.writestr(info, f.read())
PY
)
rm -rf "$STAGE"
echo "$ZIP ($(du -h "$ZIP" | cut -f1))"
