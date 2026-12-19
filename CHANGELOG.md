# Changelog

What changed in each release of Torchlight for the RG353V (Torchlight Rekindled built for ArkOS). The newest is at
the top.

## v1.0.7 (2026-12-19)
- The new frame rate limit is 60 fps. Short runs on the RG353V measured 49-56 fps in town and the first mine.
  Two crowded combat tests averaged 32 and 36 fps. Heavy fights can still dip below 30 fps.
- The GPU can skip more dungeon scenery outside the camera. The engine reuses enemy and skill data and
  prepares common combat effects and entrance animations during loading.
- The HUD stays at 640 x 480 and the world at 512 x 384. New installs turn off 4x scene anti-aliasing to save
  GPU time. Thin edges can shimmer. Set `scene_msaa=4` if you prefer smoother edges.

**Upgrading from v1.0.2 or earlier?** Hold **L1** while starting Torchlight with Wi-Fi on, or extract the
release ZIP over your existing port. Your saves and `config.txt` are preserved. To use the new defaults,
close the game, edit these two lines in `ports/torchlight/config.txt` and restart it.

```ini
frame_lock=60
scene_msaa=0
```

## v1.0.2 (2026-12-10)
- **The right button letters.** PortMaster maps the RG353V's pad by its printed letters (the game's A is the
  RG353V's A, on the right), but the button pictures were drawn by the Xbox pad's places, so every prompt showed the
  wrong letter (confirm said B, delete said X). The icons now show A B X Y in the RG353V's colours on the right
  buttons, and the texts that had been changed to "Press B" are back to "Press A". Copies set up by v1.0.0-v1.0.1
  are put right by the first start (no need of the original files). On Load Character, **Y** deletes a hero.
- **The hero no longer turns invisible** after a level loads: the level warm-up now leaves OGRE's GPU-skinning
  choice for each character right (the v1.0.1 workaround is gone; the whole warm-up runs again).
- **Fewer stutters in play**: file lookups that walked all 22,000 archive entries (a monster's first appearance, a
  loot item's first drop, the first spawner missile) are indexed once; a gold pickup or a kill no longer rebuilds
  the closed inventory menu; the missile list and the loot tables are made behind the loading screen.
- **The pet no longer shakes**: route following aimed too short a way ahead for 30 fps, so the wolf (and monsters)
  zig-zagged; it no longer walks on the spot when held; its walk / run / idle changes blend; the hero's shadow is
  drawn every frame.
- **No repeating flash in town**: a hidden character's looping cast (Alric's henchman at the start of a new game)
  no longer spawns its effect.
- **The intro story** shows its text at once, with the A button beside Continue.
- **Menu sounds everywhere**: the scroll click in the main menu, Load Character, Help & Controls and New Character
  (it never played: the main menu's check read the wrong value), and the open / close sounds on Load Character,
  Help, New Character, the waypoint menu and the NPC quest dialog. The on-screen keyboard's legend shows the right
  letters.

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
