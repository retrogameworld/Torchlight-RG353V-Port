// Torchlight (RG353V, wpb round 4): the A/B switch of the renderer's per-unit step caches.
// TL_WPB_OFF unset = on; "1" or "all" = everything off; else a comma list: "r4" turns off every
// part of this round, or a part's own tag ("r4themes", "r4labels").
// TL_WPB_CHECK=1: each part also runs the upstream path and reports the first 8 differences.
// Every answer is read once (function statics): no getenv per call.
#pragma once

#include <cstdlib>
#include <cstring>

namespace tl::core {

inline bool wpb_r4_on(const char* part) {
    const char* off = std::getenv("TL_WPB_OFF");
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

inline bool wpb_r4_check() {
    static const bool on = [] {
        const char* check = std::getenv("TL_WPB_CHECK");
        return check != nullptr && *check != '\0' && std::strcmp(check, "0") != 0;
    }();
    return on;
}

inline bool wpb_r4_themes() {
    static const bool on = wpb_r4_on("r4themes");
    return on;
}

inline bool wpb_r4_labels() {
    static const bool on = wpb_r4_on("r4labels");
    return on;
}

/// One report line per difference, the first 8 of a part only (`count` is the part's own).
inline bool wpb_r4_report(unsigned& count) {
    if (count >= 8) return false;
    ++count;
    return true;
}

}  // namespace tl::core
