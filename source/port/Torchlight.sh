#!/bin/bash
# Torchlight (Xbox 360 version) for ArkOS on the RG353V: Torchlight Rekindled
# (https://github.com/GreenSwampDweller/torchlight-rekindled), a reimplementation that follows the
# Xbox 360 release, built for ArkOS (aarch64, glibc 2.30, OpenGL ES through SDL2's KMSDRM screen).
# Port: https://github.com/retrogameworld/Torchlight-RG353V-Port
# Uses only PortMaster's control.txt, so it works with any PortMaster.
#
# Hold L1 while starting it: checks GitHub for a newer version of the port first (torchlight/update.sh).
# The first start (and after a new pak.zip is copied in) checks your game files and makes the handheld's
# changes to them (torchlight/setup/setup.sh); after that the game starts at once.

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
get_controls

CUR_TTY=/dev/tty0
$ESUDO chmod 666 $CUR_TTY

# The port's folder beside this script (ports/torchlight); PortMaster's usual place if not found.
PORTDIR="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
[ -d "$PORTDIR/torchlight" ] || PORTDIR="/$directory/ports"
GAMEDIR="$PORTDIR/torchlight"
cd "$GAMEDIR" || exit 1
printf "\033c" > $CUR_TTY

# L1 held while starting: the updater, run from a copy in /tmp so it can replace the port's files (this one
# included); it starts the game afterwards.
if [ -z "$TL_UPDATE_CHECKED" ] && [ -f "$GAMEDIR/update.sh" ] && python3 "$GAMEDIR/l1held.py" 2>/dev/null; then
  cp -f "$GAMEDIR/update.sh" /tmp/torchlight-update.sh && exec bash /tmp/torchlight-update.sh "$PORTDIR"
fi

# The settings: config.txt is yours (an update never replaces it); a fresh one from the port's defaults.
[ -f "$GAMEDIR/config.txt" ] || cp "$GAMEDIR/config.default.txt" "$GAMEDIR/config.txt"

# Your game files checked, and the handheld's changes made to them, once (and again after a new pak.zip).
if ! bash "$GAMEDIR/setup/setup.sh" "$GAMEDIR" "$PORTDIR" > $CUR_TTY 2>&1; then
  sleep 10
  printf "\033c" > $CUR_TTY
  exit 1
fi

# The blinking console cursor off while the game runs.
printf "\033[?25l" > $CUR_TTY
ROWS=30; COLS=80
read -r ROWS COLS < <(stty -F $CUR_TTY size 2>/dev/null) || true
[ "${ROWS:-0}" -gt 0 ] 2>/dev/null || ROWS=30; [ "${COLS:-0}" -gt 0 ] 2>/dev/null || COLS=80
printf "\033c\033[2J\033[%d;%dH\033[0;37mLoading...\033[0m" $((ROWS / 2)) $(((COLS - 10) / 2 + 1)) > $CUR_TTY

export SDL_GAMECONTROLLERCONFIG="$sdl_controllerconfig"
export LD_LIBRARY_PATH="$GAMEDIR/libs:$LD_LIBRARY_PATH"

# The four big cores at full speed while it runs, the governor put back after.
GOV=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)
echo performance | $ESUDO tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor > /dev/null 2>&1
# The GPU and the memory at full clock too. EmulationStation starts ports with its "ondemand" profile, where
# the GPU (simple_ondemand) and the memory (dmc_ondemand) clock down whenever the 30 fps lock leaves them
# idle between frames - and the next frame is then late. Their governors are put back after.
GPUGOV=/sys/devices/platform/fde60000.gpu/devfreq/fde60000.gpu/governor
DMCGOV=/sys/devices/platform/dmc/devfreq/dmc/governor
OLDGPU=$(cat $GPUGOV 2>/dev/null); OLDDMC=$(cat $DMCGOV 2>/dev/null)
echo performance | $ESUDO tee $GPUGOV $DMCGOV > /dev/null 2>&1
# The CPU held at cpu_max MHz (config.txt, 1800 by default): at its top step (1992) the RK3566 heats to
# 82 C and the thermal manager cuts it to 1416 in bursts, which costs frames; at 1800 it stays near 76 C
# and every frame of the 30 fps lock holds. The limit is put back after.
CPUMAX=$(grep -oE "^cpu_max=[0-9]+" "$GAMEDIR/config.txt" 2>/dev/null | cut -d= -f2)
CPUMAX=${CPUMAX:-1800}
OLDMAX=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq 2>/dev/null)
echo $((CPUMAX * 1000)) | $ESUDO tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_max_freq > /dev/null 2>&1
# The pile-up governor may lift the cap to 1992 MHz for short pile-ups (below 79 C) and puts it back: it may
# write this one file while the game runs; its permissions are put back after.
CAPFILE=/sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq
CAPMODE=$(stat -c %a $CAPFILE 2>/dev/null)
$ESUDO chmod 666 $CAPFILE 2>/dev/null

# The pile-up governor's strongest step (only while a dense fight drops frames): fewer new particles
# (x0.45 at level 2, x0.25 at level 3) and half-rate skeleton poses from 7 / 4 units away from the hero.
export TL_WPB_SCALE2="${TL_WPB_SCALE2:-0.45}" TL_WPB_SCALE3="${TL_WPB_SCALE3:-0.25}"
export TL_WPC_FAR2="${TL_WPC_FAR2:-7}" TL_WPC_FAR3="${TL_WPC_FAR3:-4}"
# The level warm-up's step that hands the level's characters to GPU skinning behind the loading screen (and makes
# their outline, shadow and highlight shaders ahead) left the hero invisible but for his weapon: off (v1.0.1).
# The rest of the warm-up stays on; the shader cache covers most of what that step made ahead.
export TL_WQC_VARIANTS_OFF="${TL_WQC_VARIANTS_OFF:-1}"

# Select + Start ends the game, as in every PortMaster port (gptokeyb's hotkey kill).
$GPTOKEYB "torchlight" &
# fps=1 in config.txt shows the frame-rate counter (the game takes it as --fps; L3 toggles it in game).
FPSARG=""
grep -q "^fps=1" "$GAMEDIR/config.txt" 2>/dev/null && FPSARG="--fps"
# The log goes to memory while it runs (a write to the SD card can hold up a frame), copied over after.
./torchlight $FPSARG ${TL_EXTRA_ARGS:+--pad-script "$TL_EXTRA_ARGS"} > /tmp/torchlight-log.txt 2>&1
cp /tmp/torchlight-log.txt "$GAMEDIR/log.txt" 2>/dev/null
pm_finish 2>/dev/null || $ESUDO kill -9 $(pidof gptokeyb gptokeyb2) 2>/dev/null

[ -n "$GOV" ] && echo "$GOV" | $ESUDO tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor > /dev/null 2>&1
[ -n "$OLDGPU" ] && echo "$OLDGPU" | $ESUDO tee $GPUGOV > /dev/null 2>&1
[ -n "$OLDDMC" ] && echo "$OLDDMC" | $ESUDO tee $DMCGOV > /dev/null 2>&1
[ -n "$CAPMODE" ] && $ESUDO chmod "$CAPMODE" $CAPFILE 2>/dev/null
[ -n "$OLDMAX" ] && echo "$OLDMAX" | $ESUDO tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_max_freq > /dev/null 2>&1
$ESUDO systemctl restart oga_events &
printf "\033c" > $CUR_TTY
printf "\033[?25h" > $CUR_TTY
