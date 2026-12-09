# Changelog

What changed in each release of Torchlight for the RG353V (Torchlight Rekindled built for ArkOS). The newest is at
the top.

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
- **Easy install:** unzip into ports, copy in pak.zip and music/, start. The first start checks the files and
  sets them up; hold L1 while starting to update.
