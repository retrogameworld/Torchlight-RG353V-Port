"""Shadow jitter (2026-12-09), ArkOS only: the shadow map is drawn every frame, also while the
projector maps take turns (map_res below 512, TL_MAP_ALTERNATE=1, or the governor's r4maps/r5maps).

Why: with the maps on alternate frames, the shadow projector is held where its map was last drawn,
so the shadow of anything that moves (the hero, the pet, a monster) is redrawn only every other
frame: at 30 fps it steps at 15 Hz under a body that moves every frame, and reads as a shaking
shadow and a jittery pet. The light map (the soft pools of the scenery's lights) still takes turns.

TL_SHADOW_HALF=1 brings back the shadow map on alternate frames (the A/B). TL_MAP_ALTERNATE=2
(light map every frame, shadow map every other) is left as it was.
"""
from _modlib import edit

L = "src/render/renderer_level.cpp"
edit(L,
     "    const bool draw_shadow = s.fresh || !odd;\n",
     "    // PORT (ArkOS, wqh): the shadow map every frame unless TL_SHADOW_HALF=1 or mode 2; a held\n"
     "    // shadow projector shows a moving caster's shadow one frame late every other frame.\n"
     "    static const bool shadow_half = [] {\n"
     "        const char* v = std::getenv(\"TL_SHADOW_HALF\");\n"
     "        return v != nullptr && *v != '\\0' && !(v[0] == '0' && v[1] == '\\0');\n"
     "    }();\n"
     "    const bool draw_shadow = s.fresh || !odd || (mode == 1 && !shadow_half);\n")
