// TL (ArkOS port): what a long frame spent on making things for the first time, for the stutter log.
// Plain C so the game's core code can read it without OGRE's headers. Totals only ever grow, except
// the two "worst" slots, which the reader clears every frame. Written from the game's thread.
#pragma once

#include <chrono>

extern "C" {
struct ogre_tl_hitch_t
{
    // Resource::load, own time (nested loads not counted twice): texture, mesh, material,
    // skeleton, GPU program (includes its GLSL compile), other.
    unsigned long long load_ns[6];
    unsigned load_n[6];
    // GLSL: compiles and links (OGRE's own timer), first use of a GL program (cache binary or
    // link, plus its uniform lookup), RTSS shader generation for a material (inclusive).
    unsigned long long compile_ns, link_ns, prog_ns, rtss_ns;
    unsigned compiles, links, progs, binaries, rtss;
    unsigned long long worst_load_ns, worst_rtss_ns;
    char worst_load[96];
    char worst_rtss[96];
};
__attribute__((weak)) extern struct ogre_tl_hitch_t ogre_tl_hitch;
}

static inline unsigned long long ogre_tl_hitch_now()
{
    return static_cast<unsigned long long>(std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count());
}
