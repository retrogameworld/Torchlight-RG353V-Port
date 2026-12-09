# Changelog

What changed in each release of Torchlight for the RG353V (Torchlight Rekindled built for ArkOS). The newest is at
the top.

## v1.0.1 (2026-12-09)
- **Fixed: the hero invisible but for his weapon** (in town and in dungeons, after a level loads). The level
  warm-up's step that hands characters to GPU skinning behind the loading screen caused it; it is off now
  (`TL_WQC_VARIANTS_OFF=1` in the launcher). The rest of the warm-up stays.
- **Install straight from your Xbox 360 dump:** put Torchlight's `58410A7E` folder (or the package file inside it)
  into `ports/torchlight/xbox360/`. The first start finds the package by its contents, takes `pak.zip` and the
  music out of it with every block checked against the package's own SHA-1 hashes, then sets them up as before.
  Copying in `pak.zip` and `music/` yourself still works.

## v1.0.0 (2026-12-09)
First release: Torchlight Rekindled of 2026-12-04 (`fc706d6`) built for ArkOS, tested on the RG353V (ArkOS,
PortMaster 2026.11).
- **Cross-built for aarch64 against glibc 2.30**; OGRE 14 with an ArkOS EGL back end (SDL2's KMSDRM screen,
  OpenGL ES), the built-in pad through SDL2.
- **A vblank-locked 30 fps** with the 3D scene at 80% and its own 4x MSAA, the HUD sharp at 640 x 480; fewer
  particles, cheaper projector maps, a pile-up governor for crowded fights; steady clocks while it runs.
- **No hitches when new things appear:** a saved shader cache, each level warmed up behind its loading screen.
- **The interface fitted to the 4:3 screen**; the RG353V's button letters and colours in the game (drawn into your
  own pak.zip on the first start), and the RG353V in How To Play.
- **Volume bar, on-screen keyboard** for names; Select + Start quits; L3 shows the frame rate.
- **Easy install:** unzip into ports, copy in your game, start. The first start checks the files and
  sets them up; hold L1 while starting to update.
