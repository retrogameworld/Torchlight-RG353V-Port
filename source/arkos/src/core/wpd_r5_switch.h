// Torchlight (RG353V, wpd round 5): the A/B switch of this round's cuts and throttles.
// TL_WPD_OFF unset = on; "1" or "all" = everything off; else a comma list: "r5" turns off every
// part of this round, or a part's own tag: "r5themes", "r5effects" (identical-result CPU cuts,
// every governor level), "r5skills" (the same), "r5labels" (ground item labels re-laid every 2nd/3rd frame, only while
// the governor is engaged). A part that is off runs exactly today's code.
// TL_WPD_CHECK=1: each identical-result cut runs the old path too and logs any difference.
// Every answer is read once (function statics).
#pragma once

#include <cstdlib>
#include <cstring>

namespace tl::core {

inline bool wpd_r5_on(const char* part) {
    const char* off = std::getenv("TL_WPD_OFF");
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

/// r5themes: step_unit_themes' per-unit machine walk without the lookups that cannot change its
/// answer (identical results).
inline bool wpd_r5_themes() {
    static const bool on = wpd_r5_on("r5themes");
    return on;
}

/// r5effects: EffectManager::calculate_effect_values() skipped when every input it reads is
/// the same as at its last run (identical results).
inline bool wpd_r5_effects() {
    static const bool on = wpd_r5_on("r5effects");
    return on;
}

/// r5labels: while the governor is engaged (level >= 1), ground item labels re-projected every
/// 2nd frame (level 3: every 3rd), full rate whenever the label set or a target changed.
inline bool wpd_r5_labels() {
    static const bool on = wpd_r5_on("r5labels");
    return on;
}

/// r5skills: step_unit_skills' playback walk without the skill-name copy and runner lookup on a
/// frame that crossed no key (identical results).
inline bool wpd_r5_skills() {
    static const bool on = wpd_r5_on("r5skills");
    return on;
}

/// TL_WPD_CHECK=1: the identical-result cuts run the old path as well and warn on a difference.
inline bool wpd_r5_check() {
    static const bool on = [] {
        const char* v = std::getenv("TL_WPD_CHECK");
        return v != nullptr && *v != '\0' && std::strcmp(v, "0") != 0;
    }();
    return on;
}

/// At most 16 warnings per kind, so a systematic difference cannot flood the log.
inline bool wpd_r5_report(unsigned& count) { return count < 16 && ++count <= 16; }

}  // namespace tl::core
