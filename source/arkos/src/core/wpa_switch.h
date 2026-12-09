// Torchlight (RG353V, wpa round 2): the A/B switch of the World-side per-frame lookups.
// TL_WPA_OFF unset = on; "1" or "all" = everything off; else a comma list: "r2" turns off every
// part of this round, or a part's own tag ("machines", "nodes", "books", "props").
// TL_WPA_CHECK=1: each part also runs the upstream lookup and reports mismatches.
// Callers keep the answers in function-statics: no getenv per call.
#pragma once

#include <cstdlib>
#include <cstring>

namespace tl::core {

inline bool wpa_r2_on(const char* part) {
    const char* off = std::getenv("TL_WPA_OFF");
    if (off == nullptr || *off == '\0') return true;
    if (std::strcmp(off, "1") == 0 || std::strcmp(off, "all") == 0) return false;
    const size_t n = std::strlen(part);
    for (const char* p = off; *p != '\0';) {
        const char* e = std::strchr(p, ',');
        const size_t len = e != nullptr ? static_cast<size_t>(e - p) : std::strlen(p);
        if ((len == n && std::strncmp(p, part, n) == 0) || (len == 2 && std::strncmp(p, "r2", 2) == 0)) {
            return false;
        }
        if (e == nullptr) break;
        p = e + 1;
    }
    return true;
}

inline bool wpa_r2_check() {
    const char* check = std::getenv("TL_WPA_CHECK");
    return check != nullptr && *check != '\0' && std::strcmp(check, "0") != 0;
}

}  // namespace tl::core
