// Torchlight (RG353V, wpa round 5): the A/B switch of the governor v2 and its trades
// (core/wpd_r4_governor.h). TL_WPA_OFF unset = on; "1" or "all" = everything off (the governor
// pinned to level 0, so every trade that follows its level is off too: today's frame); else a
// comma list: "r5" turns off every part of this round, or a part's own tag:
//   r5gov     the governor (pinned to level 0)
//   r5maps    level >= 1: light and shadow projector maps on alternate frames
//   r5outline level >= 2: the see-through outline only for the hero, the pet and the target
//   r5small   level 3: small units and small clutter left out of the shadow map
// TL_WPD_OFF=1/all (round 4's switch) pins the governor to 0 as well. Every answer is read once.
#pragma once

#if defined(TL_PLATFORM_ARKOS)

#include <cstdlib>
#include <cstring>

namespace tl::core {

/// Whether `list` (a comma list) names `part` or `round`.
inline bool wpa_r5_list_has(const char* list, const char* part, const char* round) {
    const size_t n = std::strlen(part);
    const size_t r = std::strlen(round);
    for (const char* p = list; *p != '\0';) {
        const char* e = std::strchr(p, ',');
        const size_t len = e != nullptr ? static_cast<size_t>(e - p) : std::strlen(p);
        if ((len == n && std::strncmp(p, part, n) == 0) || (len == r && std::strncmp(p, round, r) == 0)) {
            return true;
        }
        if (e == nullptr) break;
        p = e + 1;
    }
    return false;
}

/// TL_WPA_OFF: whether `part` of this round is on (not read once: callers keep the answer).
inline bool wpa_r5_on(const char* part) {
    const char* off = std::getenv("TL_WPA_OFF");
    if (off == nullptr || *off == '\0') return true;
    if (std::strcmp(off, "1") == 0 || std::strcmp(off, "all") == 0) return false;
    return !wpa_r5_list_has(off, part, "r5");
}

/// TL_WPD_OFF=1/all: round 4's "everything off".
inline bool wpd_all_off() {
    static const bool all = [] {
        const char* off = std::getenv("TL_WPD_OFF");
        return off != nullptr && (std::strcmp(off, "1") == 0 || std::strcmp(off, "all") == 0);
    }();
    return all;
}

inline bool wpa_r5_maps() {
    static const bool on = wpa_r5_on("r5maps");
    return on;
}

inline bool wpa_r5_outline() {
    static const bool on = wpa_r5_on("r5outline");
    return on;
}

inline bool wpa_r5_small() {
    static const bool on = wpa_r5_on("r5small");
    return on;
}

/// TL_GOV_SMALL: a unit (or clutter) whose scaled mesh bounding radius is below this (world
/// units) casts no blob shadow at level 3. Default 0.9: below a man-sized unit's radius.
inline float wpa_r5_small_radius() {
    static const float radius = [] {
        const char* v = std::getenv("TL_GOV_SMALL");
        if (v == nullptr || *v == '\0') return 0.9f;
        char* end = nullptr;
        const float f = std::strtof(v, &end);
        return end != v && f >= 0.0f ? f : 0.9f;
    }();
    return radius;
}

/// TL_GOV_UNITS (6) hostile units within TL_GOV_RADIUS (16) world units of the hero, or
/// TL_GOV_MISSILES (8) missiles in flight, make the combat signal.
inline unsigned wpa_r5_env_count(const char* name, unsigned fallback) {
    const char* v = std::getenv(name);
    if (v == nullptr || *v == '\0') return fallback;
    char* end = nullptr;
    const long n = std::strtol(v, &end, 10);
    return end != v && n > 0 ? static_cast<unsigned>(n) : fallback;
}

inline unsigned wpa_r5_combat_units() {
    static const unsigned n = wpa_r5_env_count("TL_GOV_UNITS", 6);
    return n;
}

inline unsigned wpa_r5_combat_missiles() {
    static const unsigned n = wpa_r5_env_count("TL_GOV_MISSILES", 8);
    return n;
}

inline float wpa_r5_combat_radius() {
    static const float radius = [] {
        const char* v = std::getenv("TL_GOV_RADIUS");
        if (v == nullptr || *v == '\0') return 16.0f;
        char* end = nullptr;
        const float f = std::strtof(v, &end);
        return end != v && f > 0.0f ? f : 16.0f;
    }();
    return radius;
}

}  // namespace tl::core

#endif  // TL_PLATFORM_ARKOS
