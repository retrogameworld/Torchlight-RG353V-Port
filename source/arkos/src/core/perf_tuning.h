// The ArkOS port's speed settings, from config.txt beside the game (read once). Every default is the game's own
// behaviour, so a missing key changes nothing. Shared by the port's speed work (see docs/PERF.md).
//   render_scale=0.7   the 3D scene drawn at this fraction of the screen (0.5-1.0), the HUD at full resolution
//   particles=0.6      particle quotas and emission rates scaled by this (0.2-1.0)
//   map_res=256        the light and shadow projector maps' size (128-512)
//   frame_lock=30      present on every 2nd vblank (30) or every one (60); 0 = as the game paces itself
//   aniso=2            anisotropic filtering (1 = trilinear only, up to 4)
//   hud_rate=2         static HUD redrawn every Nth frame (1 = every frame)
//   scene_msaa=4       MSAA samples of the scaled 3D scene (0 = none; only with render_scale below 1)
//   pipeline=0         present each frame at once (no overlap of the GPU's work with the next frame)
//   fps=1              the FPS counter (the launcher's --fps; the Options screen's Show FPS writes it)
#pragma once

#include <string>

namespace tl::perf {

float render_scale();  // default 1.0
float particles();     // default 1.0
int map_res();         // default 512
int frame_lock();      // default 0
int aniso();           // default 4
int hud_rate();        // default 1
int scene_msaa();      // default 4
bool pipeline();       // default true: the swap held into the next frame (with the composer)

/// Sets `key=value` in config.txt (the line replaced, or added). Values read above keep the start's.
void set_value(const char* key, const std::string& value);

}  // namespace tl::perf
