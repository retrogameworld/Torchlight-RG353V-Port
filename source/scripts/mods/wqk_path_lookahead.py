"""Route wobble (2026-12-09), ArkOS only: a unit following a route steers at a point at least one frame's
move ahead on it, not 0.1 ahead, so at 30 fps it no longer zig-zags across its route.

Why: LevelScript::update_pathing (`CCharacter::updatePathing`) aims each frame at the route point 0.1 past
the nearest one, then moves speed * delta toward it. At the 30 fps lock a running unit moves farther than
that (the wolf: 0.275 a frame), so from any small sideways offset it overshoots the line, and the next
frame overshoots back: a steady left-right zig-zag. Traced on the wolf in town: in 53-74% of its moving
frames the step direction swings ~80 degrees the other way (facing 97, steps at 137 / 54 / 137 / 54 ...),
the body jumping ~0.16 sideways every frame - "he is shaking when he is running". At 60 fps the step
(0.14) is short enough that the offset dies out, which is why the 0.1 worked where it was written.
The point aimed at is now max(0.1, this frame's move) ahead: the move lands on the route instead of across
it. The speed is worked out exactly as the steer below it does (walk/run, speed_multiplier, Berserk,
velocity_scale). Facing, stop tests and the route itself are untouched. Every route-following unit gains.

TL_PATH_AHEAD_OFF=1 brings back the 0.1 (the A/B).
"""
from _modlib import edit

SM = "src/core/script_movement.cpp"
edit(SM, "#include <cmath>\n#include <vector>\n", "#include <cmath>\n#include <cstdlib>\n#include <vector>\n")
edit(SM,
     "    const float ahead = std::min(along + 0.1f, c.route.length());\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // PORT (ArkOS, wqk): at least this frame's move ahead, or a 30 fps step overshoots the route\n"
     "    // and the unit zig-zags across it (see scripts/mods/wqk_path_lookahead.py).\n"
     "    static const bool wqk_off = [] {\n"
     "        const char* v = std::getenv(\"TL_PATH_AHEAD_OFF\");\n"
     "        return v != nullptr && *v != '\\0' && !(v[0] == '0' && v[1] == '\\0');\n"
     "    }();\n"
     "    float wqk_reach = 0.1f;\n"
     "    if (!wqk_off) {\n"
     "        float s = character_speed(c, stats.movement.walking_speed);\n"
     "        if (c.run && !(stats.movement.running_speed <= stats.movement.walking_speed)) {\n"
     "            s = character_speed(c, stats.movement.running_speed);\n"
     "        }\n"
     "        const float f = speed_multiplier(c, stats);\n"
     "        s = s * f;\n"
     "        if (c.ai_flags.has(AIFlag::Berserk)) s = s * (f * 1.5f);\n"
     "        const float step = s * c.motion.velocity_scale * delta;\n"
     "        if (step > wqk_reach && step < 10.0f) wqk_reach = step;\n"
     "    }\n"
     "    const float ahead = std::min(along + wqk_reach, c.route.length());\n"
     "#else\n"
     "    const float ahead = std::min(along + 0.1f, c.route.length());\n"
     "#endif\n")

# ---------------------------------------------------------------------------------------------------------
# Stall guard: a unit on a route that is held where it stands without the collision calling it a wall (the
# wolf in the town, pushed back each frame by what it treads on: pathing=1, against_wall=0, the destination
# 3 away, position wobbling +-0.01) walks or runs in place until its AI happens to pick another point - 7 s
# and more in the traces, the walk cycle playing on the spot. After 0.5 s with under a fifth of its move
# made, the route is dropped as updateMotion drops it near the destination: the gait goes back to Idle and
# the AI routes the unit again in its own time. TL_PATH_STALL_OFF=1 turns this half off.
H = "src/core/script.h"
edit(H,
     "        float since_replan = 10.0f;  ///< +0x27c, 10 from the constructor\n",
     "        float since_replan = 10.0f;  ///< +0x27c, 10 from the constructor\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        float wqk_stall = 0.0f;  ///< PORT (ArkOS, wqk): time on a route making under a fifth of its move\n"
     "#endif\n")
SU = "src/core/script_units.cpp"
edit(SU,
     "        const Vec3 was = c.motion.position;\n"
     "        timed(Section::Motion, [&] { update_motion(delta, *collision_, c.motion, passability_); });\n",
     "        const Vec3 was = c.motion.position;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        const float wqk_want = std::sqrt(c.motion.velocity.x * c.motion.velocity.x +\n"
     "                                         c.motion.velocity.z * c.motion.velocity.z) *\n"
     "                               c.motion.velocity_scale * delta;\n"
     "#endif\n"
     "        timed(Section::Motion, [&] { update_motion(delta, *collision_, c.motion, passability_); });\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        // PORT (ArkOS, wqk stall guard): see scripts/mods/wqk_path_lookahead.py.\n"
     "        static const bool wqk_stall_off = [] {\n"
     "            const char* v = std::getenv(\"TL_PATH_STALL_OFF\");\n"
     "            return v != nullptr && *v != '\\0' && !(v[0] == '0' && v[1] == '\\0');\n"
     "        }();\n"
     "        if (!wqk_stall_off && c.pathing && !c.motion.against_wall && wqk_want > 0.02f) {\n"
     "            const float mx = c.motion.position.x - was.x;\n"
     "            const float mz = c.motion.position.z - was.z;\n"
     "            if (std::sqrt(mx * mx + mz * mz) < 0.2f * wqk_want) {\n"
     "                c.wqk_stall += delta;\n"
     "            } else {\n"
     "                c.wqk_stall = 0.0f;\n"
     "            }\n"
     "            if (0.5f <= c.wqk_stall) {\n"
     "                c.wqk_stall = 0.0f;\n"
     "                stop_pathing(c);\n"
     "            }\n"
     "        } else {\n"
     "            c.wqk_stall = 0.0f;\n"
     "        }\n"
     "#endif\n")
edit(SU, "#include <cmath>\n#include <cstdio>\n", "#include <cmath>\n#include <cstdio>\n#include <cstdlib>\n")
