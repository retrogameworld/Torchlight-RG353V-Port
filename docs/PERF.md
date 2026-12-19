# Torchlight on the RG353V: the speed work

## v1.0.7 on the RG353V

The display and HUD run at 640 x 480. The 3D scene uses 512 x 384, with scene MSAA off and a 60 fps
ceiling. Two five-second samples in town averaged 52.6 and 56.2 fps. In the first mine they averaged
50.4 and 48.6 fps. These are short samples from the release executable.

For combat, we replayed two encounters with a fixed seed and an invulnerable hero. Each sample covered
roughly 20-24 seconds. The comparison build was an internal test build with 4x scene MSAA.
The results include both the rendering setting change and engine optimizations.

| Encounter | Nearby enemies | Previous test build (fps) | v1.0.7 (fps) | Slowest 30 frames in v1.0.7 (fps) |
|---|---:|---:|---:|---:|
| Tomb of the Awakened | 16 | 29.7 | 32.1 | 29.7 |
| Black Palace | 8 | 29.1 | 35.9 | 28.7 |

The share of frames taking longer than 33.33 ms fell from 43% to 22% in the Tomb and from 51% to 15%
in Black Palace. Attack timing varies between runs. The handheld also throttled under sustained load.
Expect occasional dips below 30 fps. For smoother edges, set `scene_msaa=4` at a cost to frame rate.

The engine groups dungeon scenery in 24-unit cells, caches mesh paths and skill templates, and prepares
six common combat materials and up to 20 entrance animations while loading each floor. OGRE and the engine
both use link-time optimization. The launcher keeps the existing 1800 MHz CPU limit.

## Earlier work on the original 30 fps profile

The source's comments and the edit scripts (`source/scripts/mods/wp*.py`, `wq*.py`) refer to the stages below.

Goal: a steady picture with the best visuals the RK3566 allows. A locked 60 fps in town is not reachable on it
(the CPU and GPU slow down as they heat), so the target became a **vblank-locked 30 fps that holds a whole
session**, with a **lower 3D resolution and a sharp HUD**, and **fewer particles**.

## Measurements before (town, full clocks, the game's per-frame log)
- 38-41 ms a frame: submit ~27 ms (draw calls 18.5, cull + animate 3.5, particles + controllers 2), present
  ~11-12 ms (waiting in the swap), update ~2, input ~0.8. 307 batches, ~140k triangles.
- No change from: vsync off, 4x MSAA off, OGRE's GL state cache, LTO.
- Heat: 63 -> 83 C in ~30 s; then GPU 400-700 MHz (of 800), CPU 1.1-1.8 GHz (of 2.0).
- Profile: 58% the game (flat), 28% the Mali driver, 6.5% libc, 5.3% libasound.

## The stages
- **Stage 0, measure:** the swap's wall time against the thread's CPU time; a GPU timer per pass; fragment
  against vertex cost; batches by pass and by queue group.
- **Stage 1:** a vblank-locked 30 (also the heat lever); projector maps 512 -> 256, their depth discarded, drawn
  on alternate frames; particles (falloff 130 -> ~40-45, particle rate 40 -> 30, max 20000 -> ~8000, quotas and
  emission x0.5-0.6 except the techniques that feed lights); anisotropy 2x.
- **Stage 2:** the 3D scene drawn into its own render target at `render_scale` with its own MSAA, and the HUD
  drawn over it at 640 x 480 (`src/render/frame_composer.cpp`); the GPU started early on each frame; the minimap
  in its own render target every few frames.
- **Stage 3:** cheaper OGRE upkeep per batch, scenery and script updates (`wpe`..`wpz`, `wqa`).
- **A pile-up governor:** level 0 in calm scenes; only while a dungeon fight drops frames it cuts particles,
  outlines, small shadows, far poses and map refresh, then puts them back.
- **Hitches:** lazy GLSL compiles with a saved shader cache, each level warmed up behind its loading screen
  (materials linked, game tables and monster sounds loaded, characters handed to GPU skinning, effects placed
  ahead), and the first kill's loot roll cached (`wqb`..`wqd`).

## Where it ended
30 fps held in town, exploring and normal fights. The heaviest fixed test scenes: the palace 4-15% of frames
late, a sunken-temple swarm ~8%, a crypt champion pack ~41-46% (82 C: the CPU drops to 1416 MHz). The CPU is held
at 1800 MHz (`cpu_max`): at its top step (1992) it heats up faster and loses more frames than it gains.
