// Torchlight (RG353V, wpd round 4): the A/B switch of the adaptive render trades
// (core/wpd_r4_governor.h). TL_WPD_OFF unset = on; "1" or "all" = everything off; else a comma
// list: "r4" turns off every trade of this round, or a trade's own tag ("r4maps", "r4outline").
// A trade that is off runs exactly today's code. Every answer is read once (function statics).
// Round 5 (wpa): r4maps/r4outline are the governor v2's r5maps/r5outline; each is on only when
// both switches leave it on (TL_WPD_OFF and TL_WPA_OFF, core/wpa_r5_switch.h).
#pragma once

#include <cstdlib>
#include <cstring>

#if defined(TL_PLATFORM_ARKOS)
#include "core/wpa_r5_switch.h"
#endif

namespace tl::core {

inline bool wpd_r4_on(const char* part) {
    const char* off = std::getenv("TL_WPD_OFF");
    if (off == nullptr || *off == '\0') return true;
    if (std::strcmp(off, "1") == 0 || std::strcmp(off, "all") == 0) return false;
    const size_t n = std::strlen(part);
    for (const char* p = off; *p != '\0';) {
        const char* e = std::strchr(p, ',');
        const size_t len = e != nullptr ? static_cast<size_t>(e - p) : std::strlen(p);
        if ((len == n && std::strncmp(p, part, n) == 0) || (len == 2 && std::strncmp(p, "r4", 2) == 0)) {
            return false;
        }
        if (e == nullptr) break;
        p = e + 1;
    }
    return true;
}

/// Level >= 1: the light map and the shadow map drawn on alternate frames.
inline bool wpd_r4_maps() {
#if defined(TL_PLATFORM_ARKOS)
    static const bool on = wpd_r4_on("r4maps") && wpa_r5_maps();
#else
    static const bool on = wpd_r4_on("r4maps");
#endif
    return on;
}

/// Level >= 2: the see-through outline only for the hero, the pet and the target (round 5).
inline bool wpd_r4_outline() {
#if defined(TL_PLATFORM_ARKOS)
    static const bool on = wpd_r4_on("r4outline") && wpa_r5_outline();
#else
    static const bool on = wpd_r4_on("r4outline");
#endif
    return on;
}

/// TL_WPD_OUTLINE_DIST: round 4's distance rule (world units, on the ground plane). Round 5 keeps
/// the outline for the hero, the pet and the target instead; kept for callers in other trees.
inline float wpd_r4_outline_dist() {
    static const float dist = [] {
        const char* v = std::getenv("TL_WPD_OUTLINE_DIST");
        if (v == nullptr || *v == '\0') return 8.0f;
        char* end = nullptr;
        const float f = std::strtof(v, &end);
        return end != v && f > 0.0f ? f : 8.0f;
    }();
    return dist;
}

}  // namespace tl::core
