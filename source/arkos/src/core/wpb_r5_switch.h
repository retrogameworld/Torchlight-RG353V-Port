// Torchlight (RG353V, wpb round 5): the A/B switch and settings of the runtime particle emission
// scale that follows the frame-budget governor (core/wpd_r4_governor.h; render/particle_wrappers.cpp).
// TL_WPB_OFF unset = on; "1" or "all" = everything off; else a comma list: "r5" turns off every
// trade of this round, or a trade's own tag ("r5emit"). A trade that is off runs exactly today's
// code. Every answer is read once (function statics).
#pragma once

#include <cstdlib>
#include <cstring>

namespace tl::core {

inline bool wpb_r5_on(const char* part) {
    const char* off = std::getenv("TL_WPB_OFF");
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

/// While the governor is engaged, ParticleUniverse emitters release fewer new particles.
inline bool wpb_r5_emit() {
    static const bool on = wpb_r5_on("r5emit");
    return on;
}

/// One TL_WPB_SCALE<n> value: a multiplier in [0.1, 1], else the fallback.
inline float wpb_r5_env_scale(const char* name, float fallback) {
    const char* v = std::getenv(name);
    if (v == nullptr || *v == '\0') return fallback;
    char* end = nullptr;
    const float f = std::strtof(v, &end);
    return end != v && f >= 0.1f && f <= 1.0f ? f : fallback;
}

/// TL_WPB_SCALE1..3: the emission multiplier at governor level 1..3, on top of `particles=`.
/// Defaults 0.75, 0.55, 0.40. Level 0 is always 1 (today's rates).
inline float wpb_r5_scale(int level) {
    static const float scales[4] = {1.0f, wpb_r5_env_scale("TL_WPB_SCALE1", 0.75f),
                                    wpb_r5_env_scale("TL_WPB_SCALE2", 0.55f),
                                    wpb_r5_env_scale("TL_WPB_SCALE3", 0.40f)};
    return level <= 0 ? 1.0f : scales[level >= 3 ? 3 : level];
}

/// TL_WPB_LOG=1: one log line per level change (emitters rescaled, the walk's microseconds).
inline bool wpb_r5_log() {
    static const bool on = [] {
        const char* v = std::getenv("TL_WPB_LOG");
        return v != nullptr && v[0] == '1' && v[1] == '\0';
    }();
    return on;
}

}  // namespace tl::core
