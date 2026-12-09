// Torchlight (RG353V, wpd round 6): the A/B switch of this round's identical-result cuts, and its
// profile.
// TL_WPD_OFF unset = on; "1" or "all" = everything off; else a comma list: "r6" turns off every
// part of this round, or a part's own tag: "r6tick" (update_unit_effects' idle fast path),
// "r6casts" (update_worn_skill_managers without the per-slot name copy), "r6swings" (reserved:
// step_monster_swings is unchanged this round, only profiled). A part that is off runs exactly
// today's code.
// TL_WPD_CHECK=1: an idle unit runs the full upstream block and is checked afterwards.
// TL_WPD_PROF=1: ns and counts inside the fight / effects / casts steps, one line every 150
// frames ("  wpd r6: ..."); no clock is read when it is off.
// Every answer is read once (function statics).
#pragma once

#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstring>

namespace tl::core {

inline bool wpd_r6_on(const char* part) {
    const char* off = std::getenv("TL_WPD_OFF");
    if (off == nullptr || *off == '\0') return true;
    if (std::strcmp(off, "1") == 0 || std::strcmp(off, "all") == 0) return false;
    const size_t n = std::strlen(part);
    for (const char* p = off; *p != '\0';) {
        const char* e = std::strchr(p, ',');
        const size_t len = e != nullptr ? static_cast<size_t>(e - p) : std::strlen(p);
        if ((len == n && std::strncmp(p, part, n) == 0) || (len == 2 && std::strncmp(p, "r6", 2) == 0)) {
            return false;
        }
        if (e == nullptr) break;
        p = e + 1;
    }
    return true;
}

/// r6tick: World::update_unit_effects runs, for a unit whose effect manager holds nothing (no
/// effect on any list, no affix, all-zero totals, no theme), only the calls that still act on
/// an empty manager (knock_back_unit with the zero push, convert_held_statuses, set_unit_stunned,
/// the STUNNED theme test, the events, update_unit_hp_of), in the same order.
inline bool wpd_r6_tick() {
    static const bool on = wpd_r6_on("r6tick");
    return on;
}

/// r6casts: update_worn_skill_managers compares each slot's item name in place (no copy).
inline bool wpd_r6_casts() {
    static const bool on = wpd_r6_on("r6casts");
    return on;
}

/// r6swings: reserved (step_monster_swings is only profiled this round).
inline bool wpd_r6_swings() {
    static const bool on = wpd_r6_on("r6swings");
    return on;
}

/// TL_WPD_CHECK=1: the identical-result cuts run the old path as well and warn on a difference.
inline bool wpd_r6_check() {
    static const bool on = [] {
        const char* v = std::getenv("TL_WPD_CHECK");
        return v != nullptr && *v != '\0' && std::strcmp(v, "0") != 0;
    }();
    return on;
}

/// TL_WPD_PROF=1: the counters below, reported every 150 frames by draw_weapon_trails.
inline bool wpd_r6_prof() {
    static const bool on = [] {
        const char* v = std::getenv("TL_WPD_PROF");
        return v != nullptr && *v != '\0' && std::strcmp(v, "0") != 0;
    }();
    return on;
}

inline uint64_t wpd_r6_now_ns() {
    return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(
                                     std::chrono::steady_clock::now().time_since_epoch())
                                     .count());
}

/// Sums since the last report.
struct WpdR6Prof {
    // step_monster_swings
    uint64_t swing_walked = 0, swing_passed = 0, swing_hits = 0;
    uint64_t swing_ns = 0, swing_hit_ns = 0, swing_events_ns = 0;
    // update_unit_effects
    uint64_t tick_units = 0, tick_idle = 0;
    uint64_t tick_ns = 0, tick_idle_ns = 0, tick_ue_ns = 0, tick_affix_ns = 0, tick_calc_ns = 0,
             tick_delete_ns = 0, tick_events_ns = 0, tick_hp_ns = 0;
    // step_unit_skills
    uint64_t cast_playbacks = 0, cast_keys = 0, cast_groups = 0;
    uint64_t cast_ns = 0, cast_trigger_ns = 0, cast_mgr_ns = 0;
    // update_worn_skill_managers, draw_weapon_trails
    uint64_t worn_ns = 0, trails_ns = 0;
    uint64_t frames = 0;
};

inline WpdR6Prof& wpd_r6_prof_data() {
    static WpdR6Prof data;
    return data;
}

/// At most 8 warnings per kind.
inline bool wpd_r6_report(unsigned& count) { return count < 8 && ++count <= 8; }

}  // namespace tl::core
