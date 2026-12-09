#!/bin/bash
# Torchlight port updater: hold L1 while starting Ports > Torchlight (Torchlight.sh runs a copy of this from
# /tmp, so it can replace this file and the launcher while it runs). Checks this port's GitHub releases over
# Wi-Fi and installs a newer one: the program and the port's own files. Never touches your game files
# (pak.zip, music/), your saves (save/) or your settings (config.txt). Then the game starts as usual.
# usage: update.sh <ports folder>

REPO="retrogameworld/Torchlight-RG353V-Port"

if [ -d "/opt/system/Tools/PortMaster/" ]; then
  controlfolder="/opt/system/Tools/PortMaster"
elif [ -d "/opt/tools/PortMaster/" ]; then
  controlfolder="/opt/tools/PortMaster"
elif [ -d "$XDG_DATA_HOME/PortMaster/" ]; then
  controlfolder="$XDG_DATA_HOME/PortMaster"
else
  controlfolder="/roms/ports/PortMaster"
fi
source "$controlfolder/control.txt"

CUR_TTY=/dev/tty0
$ESUDO chmod 666 $CUR_TTY
PORTDIR="${1:-/$directory/ports}"
GAMEDIR="$PORTDIR/torchlight"
TMP=/tmp/torchlight-update
say() { echo "$*" > $CUR_TTY; }
# Back to the launcher (a fresh read of it, updated or not), which starts the game without asking again.
play() {
  sleep "${1:-3}"
  printf "\033c" > $CUR_TTY
  rm -f /tmp/torchlight-update.sh
  TL_UPDATE_CHECKED=1 exec bash "$PORTDIR/Torchlight.sh"
}

printf "\033c" > $CUR_TTY
say ""
say "  Torchlight - Update"
say "  ==================="
say ""
CURRENT=$(cat "$GAMEDIR/VERSION" 2>/dev/null || echo "none")
say "  Installed: $CURRENT"
say "  Checking GitHub..."

INFO=$(curl -fsSL --max-time 20 "https://api.github.com/repos/$REPO/releases/latest" 2>/dev/null)
if [ -z "$INFO" ]; then
  say "  Couldn't reach GitHub. Is Wi-Fi on?"
  say "  Starting the game as it is..."
  play 5
fi
read -r LATEST URL < <(printf '%s' "$INFO" | python3 -c '
import json, sys
r = json.load(sys.stdin)
url = next((a["browser_download_url"] for a in r.get("assets", []) if a["name"].lower().endswith(".zip")), "")
print(r.get("tag_name", ""), url)')
if [ -z "$LATEST" ] || [ -z "$URL" ]; then
  say "  No release found on GitHub."
  play 5
fi
say "  Latest:    $LATEST"
if [ "$LATEST" = "$CURRENT" ]; then
  say ""
  say "  You have the latest version."
  play 3
fi

say ""
say "  Downloading $LATEST..."
rm -rf "$TMP" && mkdir -p "$TMP"
if ! curl -fsSL --max-time 600 -o "$TMP/update.zip" "$URL"; then
  say "  The download failed. Try again later."
  rm -rf "$TMP"; play 5
fi
say "  Unpacking..."
if ! unzip -q -o "$TMP/update.zip" -d "$TMP/new" || [ ! -f "$TMP/new/torchlight/torchlight" ]; then
  say "  The download is damaged. Try again later."
  rm -rf "$TMP"; play 5
fi

say "  Installing (your game files, saves and settings stay)..."
# The release holds none of your files (pak.zip, music/, save/, config.txt), so it's copied over as it is.
cp -rf "$TMP/new/torchlight/." "$GAMEDIR/"
chmod 755 "$GAMEDIR/torchlight"
for f in "$TMP/new/"*.sh; do
  [ -f "$f" ] && cp -f "$f" "$PORTDIR/" && chmod 755 "$PORTDIR/$(basename "$f")"
done
if [ -d "$TMP/new/images" ]; then
  mkdir -p "$PORTDIR/images" && cp -f "$TMP/new/images/"* "$PORTDIR/images/" 2>/dev/null
fi
echo "$LATEST" > "$GAMEDIR/VERSION"
rm -rf "$TMP"
sync

say ""
say "  Updated to $LATEST. Starting the game..."
play 4
