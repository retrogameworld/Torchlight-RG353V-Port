// Torchlight (RG353V, wpa round 4): the A/B switch of the combat caches (missiles, collider
// sweeps, unit effects).
// TL_WPA_OFF unset = on; "1" or "all" = everything off; else a comma list: "r4" turns off every
// part of this round, or a part's own tag ("r4missiles", "r4sweeps", "r4effects").
// TL_WPA_CHECK=1: each part also runs the upstream path and reports the first 8 differences
// (TL_LOG_INFO and stderr).
// Every answer is read once (function statics): no getenv per call.
#pragma once

#include <cstdlib>
#include <cstring>

namespace tl::core {

inline bool wpa_r4_on(const char* part) {
    const char* off = std::getenv("TL_WPA_OFF");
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

inline bool wpa_r4_check() {
    static const bool on = [] {
        const char* check = std::getenv("TL_WPA_CHECK");
        return check != nullptr && *check != '\0' && std::strcmp(check, "0") != 0;
    }();
    return on;
}

/// The missile loop's hooks built once per step_missiles() call, the sweep's scratch reused.
inline bool wpa_r4_missiles() {
    static const bool on = wpa_r4_on("r4missiles");
    return on;
}

/// The collider sweep's node id -> entity resolved once per step_missiles() call, not per sweep.
inline bool wpa_r4_sweeps() {
    static const bool on = wpa_r4_on("r4sweeps");
    return on;
}

/// A unit's effect tick without the per-unit vectors and repeated lookups.
inline bool wpa_r4_effects() {
    static const bool on = wpa_r4_on("r4effects");
    return on;
}

/// How many CHECK differences were reported so far (the first 8 are).
inline int& wpa_r4_check_reports() {
    static int reports = 0;
    return reports;
}

}  // namespace tl::core
