// Torchlight (RG353V, wpc round 5): the A/B switch and the numbers of the half-rate skeletal poses
// (render/renderer_poses.cpp, tag "r5pose"). While the frame-budget governor is engaged
// (core/wpd_r4_governor.h, level >= 1) a unit away from the hero works out its skeleton's pose
// every 2nd (or 3rd) frame and shows its previous pose in between; its animation time, its node
// and everything the game reads still advance every frame.
// TL_WPC_OFF unset = on; "1" or "all" = everything off; else a comma list: "r5" turns off every
// part of this round, or a part's own tag ("r5pose"). Earlier rounds' parsers ignore these tags,
// and this one ignores theirs. Off = exactly today's pose pass.
// Distances are world units on the ground plane from the hero's node (the 640x480 view is about
// 24 wide):
//   TL_WPC_FAR1  (14) level 1: farther than this, every 2nd frame
//   TL_WPC_FAR2  (9)  level 2: farther than this, every 2nd frame
//   TL_WPC_FAR3  (6)  level 3: farther than this, every 2nd frame
//   TL_WPC_FAR3B (14) level 3: farther than this, every 3rd frame
//   TL_WPC_SHORT (0.4) a playing non-looping animation shorter than this (seconds) keeps full rate
//   TL_WPC_LOG=1      a line every ~5 s: held / full-rate poses per frame and the level
// Every answer is read once (function statics): no getenv per frame.
#pragma once

#include <cstdlib>
#include <cstring>

namespace tl::core {

inline bool wpc_r5_on(const char* part) {
    const char* off = std::getenv("TL_WPC_OFF");
    if (off == nullptr || *off == '\0') return true;
    if (std::strcmp(off, "1") == 0 || std::strcmp(off, "all") == 0) return false;
    const size_t n = std::strlen(part);
    for (const char* p = off; *p != '\0';) {
        const char* e = std::strchr(p, ',');
        const size_t len = e != nullptr ? static_cast<size_t>(e - p) : std::strlen(p);
        if ((len == n && std::strncmp(p, part, n) == 0) || (len == 2 && std::strncmp(p, "r5", 2) == 0)) {
            return false;
        }
        if (e == nullptr) break;
        p = e + 1;
    }
    return true;
}

/// Governor level >= 1: far units' skeleton poses at half (third) rate.
inline bool wpc_r5_pose() {
    static const bool on = wpc_r5_on("r5pose");
    return on;
}

inline float wpc_r5_env(const char* name, float fallback) {
    const char* v = std::getenv(name);
    if (v == nullptr || *v == '\0') return fallback;
    char* end = nullptr;
    const float f = std::strtof(v, &end);
    return end != v && f >= 0.0f ? f : fallback;
}

/// The squared ground distances of the hold rules, by governor level (index 0 unused).
struct WpcR5Dist {
    float half2[4] = {0.0f, 0.0f, 0.0f, 0.0f};  ///< farther: every 2nd frame
    float third2 = 0.0f;                        ///< level 3, farther: every 3rd frame
    float short_len = 0.4f;                     ///< seconds
};

inline const WpcR5Dist& wpc_r5_dist() {
    static const WpcR5Dist dist = [] {
        WpcR5Dist d;
        const float far1 = wpc_r5_env("TL_WPC_FAR1", 14.0f);
        const float far2 = wpc_r5_env("TL_WPC_FAR2", 9.0f);
        const float far3 = wpc_r5_env("TL_WPC_FAR3", 6.0f);
        const float far3b = wpc_r5_env("TL_WPC_FAR3B", 14.0f);
        d.half2[1] = far1 * far1;
        d.half2[2] = far2 * far2;
        d.half2[3] = far3 * far3;
        d.third2 = far3b * far3b;
        d.short_len = wpc_r5_env("TL_WPC_SHORT", 0.4f);
        return d;
    }();
    return dist;
}

inline bool wpc_r5_log() {
    static const bool on = [] {
        const char* v = std::getenv("TL_WPC_LOG");
        return v != nullptr && *v != '\0' && std::strcmp(v, "0") != 0;
    }();
    return on;
}

}  // namespace tl::core
