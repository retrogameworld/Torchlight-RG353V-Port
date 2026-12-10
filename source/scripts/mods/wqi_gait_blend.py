"""Gait blend (2026-12-09), ArkOS only: a monster's or pet's change of gait (Idle / Walk / Run,
Stunned, a mimic's Asleep) is cross-faded over 0.2 s instead of switched in one frame.

Why: LevelScript's gait update (script_characters.cpp, `CCharacter::updateAnimation`'s locomotion
choice) sent its Animation event with the default blend of 0, so the renderer's animator played
the new gait at once (ModelAnimator::play) and the pose snapped. A pet keeps station by running to
a point near its master, stopping, idling and running again (`CMonster::idleAI`), several times a
second while the hero walks, so the wolf's body popped between its run and idle poses: the
"jittery" pet. The engine's own blends are 0.2 s almost everywhere (`blendAnimation(.., 0.2, ..)`
for idle, fidget, stun, attacks, the queued IDLE); the gait takes the same. A looping gait sent
again at a new rate carries on from its time (ModelAnimator::blend's older-record rule).

TL_GAIT_BLEND_OFF=1 brings back the one-frame switch (the A/B).
"""
from _modlib import edit

SC = "src/core/script_characters.cpp"
edit(SC, "#include <cmath>\n#include <cstdio>\n", "#include <cmath>\n#include <cstdio>\n#include <cstdlib>\n")
edit(SC,
     "    e.text = gait;\n"
     "    e.rate = rate;\n",
     "    e.text = gait;\n"
     "    e.rate = rate;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // PORT (ArkOS, wqi): cross-faded as the engine's other blends (0.2 s), not snapped.\n"
     "    static const bool gait_snap = [] {\n"
     "        const char* v = std::getenv(\"TL_GAIT_BLEND_OFF\");\n"
     "        return v != nullptr && *v != '\\0' && !(v[0] == '0' && v[1] == '\\0');\n"
     "    }();\n"
     "    if (!gait_snap) e.blend = 0.2f;\n"
     "#endif\n")
