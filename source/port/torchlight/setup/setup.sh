#!/bin/bash
# Torchlight for the RG353V: the first start's setup, run by Torchlight.sh before every start (it returns at
# once when nothing changed). Its output goes to the screen.
#   0. with no pak.zip yet: finds Torchlight's package from your Xbox 360 dump (ports/torchlight/xbox360/, at any
#      depth, whatever its name) and takes pak.zip and music/ out of it (setup/xbox360.py, every block checked);
#   1. finds your pak.zip (the Xbox 360 release's game archive) in ports/torchlight and checks it;
#   2. makes the handheld's changes to it (setup/patch_pak.py: the RG353V's buttons in the icons and texts),
#      keeping the five original files in setup/original.zip;
#   3. checks the music/ folder;
#   4. adds Torchlight's picture to EmulationStation's game list (ports/images/Torchlight.png).
# It runs again by itself when a different pak.zip is copied in.
# usage: setup.sh <ports/torchlight> <ports>     exit 0: ready to play, 1: something is missing (shown)

G=${1:?game folder}
PORTDIR=${2:-$(dirname "$G")}
S="$G/setup"
STAMP_FILE="$S/done.txt"
XBOX_MD5="181a93f9a6ab208dde7f50d640fd6452"  # the Xbox 360 release's pak.zip (139,907,625 bytes)

PAK=""
for n in pak.zip Pak.zip PAK.ZIP; do [ -f "$G/$n" ] && { PAK="$G/$n"; break; }; done
STAMP=""
# (the setup's version in the stamp: v1.0.2 drew the face buttons' letters right, so an earlier setup is redone)
SETUP_VERSION=2
[ -n "$PAK" ] && STAMP="$(stat -c '%s %Y' "$PAK") setup$SETUP_VERSION"
[ -n "$STAMP" ] && [ -f "$STAMP_FILE" ] && [ "$(cat "$STAMP_FILE")" = "$STAMP" ] && exit 0

printf "\033c\033[?25l"
echo ""
echo "  Torchlight - setup"
echo "  =================="
echo ""
if [ -z "$PAK" ]; then
  # Torchlight from an Xbox 360 dump: its package file (found by its contents, in xbox360/ at any depth or
  # beside the program), with pak.zip and music/ taken out of it.
  PLACES=("$G/xbox360")
  while IFS= read -r f; do PLACES+=("$f"); done < <(find "$G" -maxdepth 1 -type f -size +50M 2>/dev/null)
  echo "  Looking for Torchlight from your Xbox 360..."
  PKG=$(python3 "$S/xbox360.py" find "${PLACES[@]}" 2>/dev/null)
  if [ -z "$PKG" ]; then
    echo ""
    echo "  Your Torchlight game files are missing."
    echo ""
    echo "  Copy Torchlight from your Xbox 360 dump into"
    echo "  ports/torchlight/xbox360/ : its 58410A7E folder, or just"
    echo "  the one big file inside it (about 200 MB, from"
    echo "  Content/0000000000000000/58410A7E/000D0000/)."
    echo ""
    echo "  (Or copy pak.zip and the music folder, if you have them,"
    echo "  into ports/torchlight/.)  See ports/torchlight/README.txt."
    exit 1
  fi
  echo "  Found: ${PKG#$G/}"
  FREE=$(df -Pk "$G" | awk 'NR==2 {print $4}')
  if [ -n "$FREE" ] && [ "$FREE" -lt 409600 ]; then
    echo ""
    echo "  Not enough free space on the SD card: 400 MB are needed"
    echo "  to take the game out and set it up. Free some space and start again."
    exit 1
  fi
  echo "  Taking out pak.zip and the music (about a minute)..."
  X="$G/.xbox360-out"
  rm -rf "$X"
  if ! python3 "$S/xbox360.py" extract "$PKG" "$X"; then
    rm -rf "$X"
    echo ""
    echo "  Your Torchlight package couldn't be read. Copy it again"
    echo "  from your Xbox 360 dump and start again."
    exit 1
  fi
  mkdir -p "$G/music"
  mv -f "$X"/music/* "$G/music/" 2>/dev/null
  mv -f "$X/pak.zip" "$G/pak.zip"
  rm -rf "$X"
  sync
  PAK="$G/pak.zip"
  FROM_PACKAGE=1
  echo ""
fi

echo "  Checking your pak.zip ($(( $(stat -c %s "$PAK") / 1048576 )) MB)..."
SUM=$(md5sum "$PAK" | cut -c1-32)
if [ "$SUM" = "$XBOX_MD5" ]; then
  echo "  The Xbox 360 release's pak.zip: OK."
else
  echo "  Not the copy this port was tested with; testing the archive..."
  # (unzip's exit 1 is warnings only: the Xbox release's archive spells some names differently in its two
  # directories, which unzip reports and readers take in their stride.)
  unzip -tqq "$PAK" > /dev/null 2>&1
  if [ $? -gt 1 ]; then
    echo ""
    echo "  Your pak.zip is damaged (or not a zip archive)."
    echo "  Copy it again from your game files."
    exit 1
  fi
  echo "  The archive is sound."
fi

# Room for zip's temporary copy of the archive while it changes it.
FREE=$(df -Pk "$G" | awk 'NR==2 {print $4}')
NEED=$(( $(stat -c %s "$PAK") / 1024 + 51200 ))
if [ -n "$FREE" ] && [ "$FREE" -lt "$NEED" ]; then
  echo ""
  echo "  Not enough free space on the SD card: $((NEED / 1024)) MB are needed"
  echo "  for a moment while pak.zip is changed. Free some space and start again."
  exit 1
fi

echo ""
echo "  Drawing the RG353V's buttons into the game..."
WORK=$(mktemp -d /tmp/torchlight-setup.XXXXXX)
python3 "$S/patch_pak.py" "$PAK" "$S/tiles" "$WORK" > "$WORK/report.txt" 2>&1
RC=$?
case $RC in
  0)
    # The originals kept (once), then the changed files put into pak.zip in their place.
    [ -f "$S/original.zip" ] || [ ! -f "$WORK/original.zip" ] || cp "$WORK/original.zip" "$S/original.zip"
    NAMES=$(python3 -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))))' "$WORK/entries.json")
    # (zip's own notes - a "unicode_mismatch" line for each of thousands of the Xbox archive's names - kept off
    # the screen; its exit status still counts)
    ( cd "$WORK/new" && echo "$NAMES" | zip -q -X "$PAK" -@ > /dev/null 2>&1 ) || {
      echo "  Couldn't change pak.zip (zip failed). It is as it was."; rm -rf "$WORK"; exit 1; }
    sync
    # Read back: the known Xbox 360 archive must now be exactly the RG353V's (patch_pak.py: 3 = already done).
    python3 "$S/patch_pak.py" "$PAK" "$S/tiles" "$WORK/check" > /dev/null 2>&1
    CHECK=$?
    if [ $CHECK -eq 1 ] || [ $CHECK -eq 2 ] || { [ "$SUM" = "$XBOX_MD5" ] && [ $CHECK -ne 3 ]; }; then
      echo "  pak.zip didn't read back right. Copy it again and start again."; rm -rf "$WORK"; exit 1
    fi
    echo "  Done: the RG353V's button letters and How To Play's picture."
    ;;
  3)
    echo "  Already done."
    ;;
  1)
    echo ""
    sed 's/^/  /' "$WORK/report.txt"
    echo ""
    echo "  This port needs the Xbox 360 version's pak.zip. A PC version's"
    echo "  Pak.zip (Steam, GOG) is not supported by this port."
    rm -rf "$WORK"
    exit 1
    ;;
  *)
    echo ""
    tail -5 "$WORK/report.txt" | sed 's/^/  /'
    echo "  The setup failed (see above). pak.zip is as it was."
    rm -rf "$WORK"
    exit 1
    ;;
esac
rm -rf "$WORK"

# The music: the level themes aren't in pak.zip. (A "Music" folder works too: renamed.)
[ ! -d "$G/music" ] && [ -d "$G/Music" ] && mv "$G/Music" "$G/music"
OGGS=$(ls "$G/music" 2>/dev/null | grep -ci '\.ogg$')
echo ""
if [ "${OGGS:-0}" -ge 15 ]; then
  echo "  Music: $OGGS tracks. OK."
else
  echo "  Music: ${OGGS:-0} of 15 tracks found. Without the music/ folder"
  echo "  the levels are silent but for their sounds. (The game runs without it.)"
  sleep 4
fi

# The picture in EmulationStation's game list (shown after the list is next reloaded).
if [ -f "$PORTDIR/images/Torchlight.png" ]; then
  python3 - "$PORTDIR/gamelist.xml" <<'PY' 2>/dev/null
import os, sys
path = sys.argv[1]
entry = """\t<game>
\t\t<path>./Torchlight.sh</path>
\t\t<name>Torchlight</name>
\t\t<desc>Torchlight (Runic Games, 2009) as it was on the Xbox 360, through Torchlight Rekindled: the console version's controls, interface, pet and armour sets, on a reimplemented engine.</desc>
\t\t<image>./images/Torchlight.png</image>
\t\t<releasedate>20110309T000000</releasedate>
\t\t<developer>Runic Games</developer>
\t\t<genre>Action RPG</genre>
\t</game>
"""
text = open(path, encoding="utf-8").read() if os.path.exists(path) else '<?xml version="1.0"?>\n<gameList>\n</gameList>\n'
if "./Torchlight.sh</path>" not in text and "</gameList>" in text:
    if os.path.exists(path):
        open(path + ".before-torchlight", "w", encoding="utf-8").write(text)
    i = text.rindex("</gameList>")
    open(path, "w", encoding="utf-8").write(text[:i] + entry + text[i:])
PY
fi

echo "$(stat -c '%s %Y' "$PAK") setup$SETUP_VERSION" > "$STAMP_FILE"
echo ""
echo "  Setup done. Starting Torchlight..."
if [ -n "$FROM_PACKAGE" ]; then
  echo ""
  echo "  (The Xbox 360 package isn't needed any more: you can delete"
  echo "  ports/torchlight/xbox360/ to free $(( $(du -sk "$G/xbox360" 2>/dev/null | cut -f1) / 1024 )) MB.)"
  sleep 4
fi
sleep 3
exit 0
