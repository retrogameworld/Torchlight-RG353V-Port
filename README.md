# Torchlight for the RG353V - Torchlight Rekindled built for ArkOS

**Torchlight** (Runic Games, 2009) as it was on the **Xbox 360**, on the **Anbernic RG353V** (ArkOS), as a
PortMaster-style port: unzip it into your ports folder, copy in your own game files, and it shows up under
**Ports**, with the console's controls and interface on the built-in pad, the RG353V's own button letters, and a
variable frame rate up to 60 fps.

![Torchlight on the RG353V](docs/Torchlight.png)

| | |
|---|---|
| ![The main menu on the RG353V](docs/title.png) | ![Orden Mines, floor 1, on the RG353V](docs/level.png) |

*Screenshots as the RG353V draws them (640 x 480): the main menu, and the Orden Mines with the RG353V's A button.*

**This is a build of [Torchlight Rekindled](https://github.com/GreenSwampDweller/torchlight-rekindled)** by
**GreenSwampDweller** and its contributors: an engine that reads your own copy of Torchlight and follows Runic's
Xbox 360 version of the game (its gamepad controls, interface, pet and armour sets), drawing with OGRE 14 and
ParticleUniverse. Rekindled runs on the Switch, Android, Windows and Linux; this project makes it run, and play
well, on ArkOS on the RG353V's small ARM CPU and OpenGL ES GPU. All the credit for the engine goes to its authors.

**No game files are or will be included.** You need your own copy of **Torchlight for the Xbox 360** (Xbox Live
Arcade), from a dump of your console: drop it in, and the port takes the game's files out of it by itself.

## What's new in v1.0.7 (2026-12-19)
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

See the [performance tests](docs/PERF.md) and [earlier changes](CHANGELOG.md).

## Differences from Torchlight Rekindled

| | Torchlight Rekindled | This port |
|---|---|---|
| Platform | Switch, Android, iOS, Windows, Linux PCs | ArkOS handhelds (aarch64, glibc 2.30), the screen through SDL2's KMSDRM and EGL, OpenGL ES |
| Frame rate on the RG353V | (no ArkOS build) | variable up to 60 fps, optional 30 fps cap |
| Picture | full resolution | 512 x 384 world with optional anti-aliasing, HUD and text at 640 x 480 |
| Screen shape | 16:9 | the interface fitted to the 4:3 640 x 480 screen |
| Button pictures | Xbox's (A B X Y, LB RB LT RT) | the RG353V's: **A B X Y** in its colours (the same letters: PortMaster maps the pad by label), **L1 R1 L2 R2**; the RG353V drawn in How To Play |
| Heavy fights | | a pile-up governor that trims particles, outlines and far animation only while a crowded fight drops frames |
| New things appearing | shader compiles and loads mid-play | a saved shader cache; each level warmed up behind its loading screen |
| Clocks | system defaults | 1800 MHz CPU limit, performance mode for GPU and memory during play, restored on exit |
| Names | the system keyboard | an on-screen keyboard driven by the pad |
| Volume buttons | | a volume bar in the corner |
| Quitting | the menu | also **Select + Start** (held half a second; it saves on the way) |
| Updating | download a new version | hold **L1** while starting Torchlight |

Everything else is Torchlight Rekindled as it is.

## Requirements
- **Your own copy of Torchlight for the Xbox 360** (Xbox Live Arcade), from a dump of your console: on its hard
  drive or USB stick the game is **one file of about 200 MB** with a long hex name, in
  `Content/0000000000000000/58410A7E/000D0000/` (`58410A7E` is Torchlight's title ID). The PC versions' `Pak.zip`
  is **not** supported by this port (it has no console interface).
- **An Anbernic RG353V with ArkOS** (tested: ArkOS 02092025, PortMaster 2026.11). Other RK3566 devices on ArkOS
  (RG353VS/M/P, RG503, RGB30) should work but are untested.

## Setup
1. **Download** **Torchlight_RG353V_v1.0.7.zip** from
   [Releases](https://github.com/retrogameworld/Torchlight-RG353V-Port/releases/latest).
2. **Unzip it into your ports folder**, the same folder your other ports' `.sh` files are in (on ArkOS
   `roms/ports`, or `roms2/ports` with two SD cards). You get:
   ```
   ports/
     Torchlight.sh            <- the game
     images/Torchlight.png    <- its picture in the game list
     torchlight/
       torchlight             <- the program
       xbox360/               <- put Torchlight from your Xbox 360 dump here
       setup/                 <- the first start's setup
       update.sh              <- the updater (hold L1 while starting Torchlight)
       RTShaderLib/  ui_pack/  config.default.txt  README.txt  licences ...
   ```
3. **Copy Torchlight from your Xbox 360 dump** into `ports/torchlight/xbox360/`: its **`58410A7E`** folder, or
   just the one big file inside it (from `Content/0000000000000000/58410A7E/000D0000/`). Names don't matter: the
   port finds the package by what is inside it. (Already have `pak.zip` and `music/` taken out? Copy those into
   `ports/torchlight/` instead.)
4. **Restart EmulationStation** (or update the game list): **Torchlight** appears under **Ports**.

**The first start** checks your files and sets them up, on screen, in about a minute:
- `pak.zip` and the `music` folder are taken out of your Xbox 360 package into `ports/torchlight/`, every block
  checked against the package's own SHA-1 hashes (afterwards the `xbox360` folder can be deleted: the game no
  longer needs it);
- `pak.zip` is checked (the Xbox 360 release's is recognised; any other is tested as an archive);
- **the RG353V's buttons** are drawn into the button icons (A B X Y in its colours, L1 R1 L2 R2), the texts that
  name the Xbox shoulder buttons are changed (LB -> L1 ...), and the RG353V is drawn into How To Play's controller picture. These are this port's own
  drawings (`torchlight/setup/tiles/`), pasted into **your** copy; the five files it changes are kept as they were
  in `torchlight/setup/original.zip`;
- the `music` folder is checked (the game also runs without it, without the level themes);
- Torchlight's picture is added to the ports' game list.

After that the game starts straight away. If you copy in a different `pak.zip`, the setup runs again by itself.

## Updating to a new version
With Wi-Fi on, **hold L1 while starting Ports > Torchlight**. It checks this repository's latest release and, if
it's newer, downloads it and replaces the program and the port's files; then the game starts as usual. It never
touches your `pak.zip`, `music/`, saves (`save/`) or settings (`config.txt`). Or download the new zip and unzip it
over the old one. What changed is in [CHANGELOG.md](CHANGELOG.md).

## Controls
The game's letters are the RG353V's printed ones: **A** (right), **B** (bottom), **X** (top), **Y** (left). Main menu >
**Help & Controls** shows them in the game.

| Button | In the game | In menus |
|---|---|---|
| Left stick / D-pad | move | move |
| **A** | interact / pick up | accept |
| **X** | attack | |
| **B**, **Y**, **L2**, **R2** | skills (put on the buttons in the Skills menu) | B: back |
| **L1 / R1** | drink a health / mana potion | change tab |
| Right stick | zoom the camera | |
| **R3** | automap | |
| D-pad **Up / Down** | the pet's stance / send the pet to town | |
| **Select** | inventory and the other menus | |
| **Start** | options menu | |
| **L3** | show / hide the frame rate | |
| **Select + Start** | **quit** (held half a second; the game saves on the way) | |

Names (a new character) are typed on an on-screen keyboard: A types, X deletes, Y switches letters, Start is done, B cancels.

On the Load Character screen **Y** deletes the selected hero (then **A** to confirm).

## Settings
`ports/torchlight/config.txt` (made from `config.default.txt` on the first start; an update never replaces it):

| Setting | Default | What |
|---|---|---|
| `render_scale` | `0.8` | the 3D world's resolution, a share of the screen (0.5-1.0); the HUD stays at 640 x 480 |
| `scene_msaa` | `0` | 3D anti-aliasing. `2` or `4` smooths edges at a performance cost |
| `frame_lock` | `60` | variable up to 60 fps. Set `30` for a two-refresh minimum |
| `particles` | `0.6` | how many particles, a share of the game's |
| `map_res` | `256` | the projected light maps' resolution |
| `cpu_max` | `1800` | the CPU limit in MHz while it runs (1992 is the top, but heats up and throttles) |
| `fps` | `0` | `1` shows the frame-rate counter from the start (L3 toggles it) |
| `aim_at_target` | `1` | a skill cast at a spot lands on the highlighted foe; `0` casts it ahead, as the console did |

## Known issues
- **Tested on the RG353V (ArkOS) only.**
- The heaviest crowded fights can still drop below 30 fps for moments (the RK3566 slows down when it is hot).
- Only the Xbox 360 `pak.zip` is supported.

## How it works
Torchlight Rekindled is written for the Switch, Android and desktops. The RG353V has a 1.8 GHz four-core
Cortex-A55, a Mali-G52 that speaks OpenGL ES, 2 GB of memory and, on ArkOS, a 2019 Ubuntu base with glibc 2.30.

- **Built for a 2019 system:** a crosstool-ng GCC 14 cross compiler with glibc 2.30 and Linux 4.19 headers,
  the C++ runtime linked in statically; headers from Debian 10's arm64 packages; the device's own SDL2, FreeType
  and zlib at run time. The program needs nothing newer than glibc 2.29.
- **OGRE on KMSDRM:** a new OGRE EGL window for ArkOS takes the screen through SDL2's KMSDRM video driver and
  OpenGL ES, presents on the display's vblank, and paces frames to it.
- **Rendering and combat** use smaller scenery batches, cached graphics state and less work per enemy spawn.
  See [docs/PERF.md](docs/PERF.md) for the measurements.
- **Loading** prepares common effects and sounds ahead of time. The engine caches compiled shaders in
  `shadercache.bin` for later runs.
- **4:3:** the console interface's layouts placed for 640 x 480.
- **The RG353V's buttons:** the port reads SDL2's game controller as PortMaster maps it, by label (SDL's A is
  the RG353V's A); the first start paints the RG353V's buttons into your own copy's button icons.

## Source code and licence
The port's source is in [`source`](source): the new files laid out as in Rekindled's tree
([`source/arkos`](source/arkos)), the edits to Rekindled and OGRE as scripts that apply them
([`source/scripts/arkos_mods.py`](source/scripts/arkos_mods.py), [`source/scripts/mods`](source/scripts/mods)),
the build scripts, and the launcher, setup and updater ([`source/port`](source/port)). The v1.0.2 baseline difference from
Rekindled `fc706d6` after a build, OGRE included, is
[`source/changes-vs-rekindled-fc706d6.patch`](source/changes-vs-rekindled-fc706d6.patch) (it also holds Rekindled's
own `patches/`, which its build applies). The build applies the additional v1.0.7 changes through
`wqn_rg353v.py` to `wqr_rg353v.py` in `source/scripts/mods/`. Use a full build with GNU `patch` installed
so both OGRE and the engine are rebuilt. It is **open source under the GNU GPL version 3**, as Torchlight
Rekindled is (see [LICENSE](LICENSE) and `source/port/torchlight/THIRD_PARTY_NOTICES.txt`).

To build, on x86-64 Linux (Debian 12/13 or WSL2), as root:
```sh
bash source/scripts/build-toolchain.sh        # GCC 14 + glibc 2.30 aarch64 cross compiler (crosstool-ng; ~30 min, once)
bash source/scripts/fetch-sysroot-extras.sh   # Debian 10 arm64 headers (drm, gbm, EGL, GLES, ALSA, udev)
TL_DEVICE_SDL=<libSDL2-2.0.so.0 copied from the handheld> bash source/scripts/tl-sysroot.sh
bash source/scripts/fetch-source.sh           # Torchlight Rekindled fc706d6 with OGRE and ParticleUniverse
bash source/scripts/build-tl.sh               # -> source/dist/
bash source/make-release.sh                   # -> dist/Torchlight_RG353V_<version>.zip
```

The source contains no game files or game art.

## Credits
- **Torchlight Rekindled** by GreenSwampDweller and its contributors, GPL-3.0: the engine and almost everything you
  see ([github.com/GreenSwampDweller/torchlight-rekindled](https://github.com/GreenSwampDweller/torchlight-rekindled))
- **OGRE** (MIT), **ParticleUniverse** (MIT), **stb_vorbis** (public domain / MIT); **SDL2**, **FreeType**, **zlib**
  from the handheld's system; the overlay's font **Aileron** by Sora Sagano (CC0)
- **PortMaster**: the launcher follows its conventions (`control.txt`, gptokeyb)
- RG353V port: the ArkOS back end, the speed work, the launcher, setup and scripts by retrogameworld (GitHub
  [retrogameworld](https://github.com/retrogameworld), Reddit [u/evillurkz](https://www.reddit.com/user/evillurkz))

Torchlight is a trademark of its owners; Xbox 360 is a trademark of Microsoft; Anbernic is a trademark of its
owner. This project is not affiliated with or endorsed by any of them, nor by Runic Games.
