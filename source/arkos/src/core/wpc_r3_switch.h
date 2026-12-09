// Torchlight (RG353V, wpc round 3): the A/B switch of the world update's caches, and the
// update sub-profiler.
// TL_WPC_OFF unset = on; "1" or "all" = everything off; else a comma list: "r3" turns off every
// part of this round, or a part's own tag ("r3anim", "r3units").
// TL_WPC_CHECK=1: each part also runs the upstream path and reports the first 8 differences.
// TL_WPC_PROF=1: advance() times each of its calls; the means print with the 5-second window.
// Every answer is read once (function statics): no getenv per call.
#pragma once

#include <cstdlib>
#include <cstring>

namespace tl::core {

inline bool wpc_r3_on(const char* part) {
    const char* off = std::getenv("TL_WPC_OFF");
    if (off == nullptr || *off == '\0') return true;
    if (std::strcmp(off, "1") == 0 || std::strcmp(off, "all") == 0) return false;
    const size_t n = std::strlen(part);
    for (const char* p = off; *p != '\0';) {
        const char* e = std::strchr(p, ',');
        const size_t len = e != nullptr ? static_cast<size_t>(e - p) : std::strlen(p);
        if ((len == n && std::strncmp(p, part, n) == 0) || (len == 2 && std::strncmp(p, "r3", 2) == 0)) {
            return false;
        }
        if (e == nullptr) break;
        p = e + 1;
    }
    return true;
}

inline bool wpc_r3_check() {
    static const bool on = [] {
        const char* check = std::getenv("TL_WPC_CHECK");
        return check != nullptr && *check != '\0' && std::strcmp(check, "0") != 0;
    }();
    return on;
}

inline bool wpc_r3_anim() {
    static const bool on = wpc_r3_on("r3anim");
    return on;
}

inline bool wpc_r3_units() {
    static const bool on = wpc_r3_on("r3units");
    return on;
}

inline bool wpc_prof_on() {
    static const bool on = [] {
        const char* v = std::getenv("TL_WPC_PROF");
        return v != nullptr && *v != '\0' && std::strcmp(v, "0") != 0;
    }();
    return on;
}

}  // namespace tl::core
