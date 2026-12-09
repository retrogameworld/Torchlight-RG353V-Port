// Torchlight (RG353V, wpa round 6): the missile step's identical-result cuts and their profile.
// TL_WPA_OFF unset = on; "1" or "all" = everything of wpa off (every round); else a comma list:
// "r6" turns off every part of this round, or a part's own tag:
//   r6broad       unit_collider_sweep: a sweep that cannot reach the collider's faces answers
//                 (true, t = 2) without the frame transform and the collider's sort and cast
//   r6breakables  the sweep's breakables (usable, with collision, their group bounds) listed once
//                 per step_missiles call, listed again after anything that can change them
//   r6pools       the missile candidate pools gathered in place, and again only when next read
// TL_WPA_CHECK=1: each cut also runs the upstream way and logs the first 8 differences.
// TL_WPA_PROF=1: '  wpa r6: ...' every 150 step_missiles calls (no clock read when unset).
// Every answer is read once (function statics).
#pragma once

#if defined(TL_PLATFORM_ARKOS)

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace tl::core {

/// Whether the comma list `list` names `part` or `round`.
inline bool wpa_r6_list_has(const char* list, const char* part, const char* round) {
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

/// TL_WPA_OFF: whether `part` of this round is on (callers keep the answer).
inline bool wpa_r6_on(const char* part) {
    const char* off = std::getenv("TL_WPA_OFF");
    if (off == nullptr || *off == '\0') return true;
    if (std::strcmp(off, "1") == 0 || std::strcmp(off, "all") == 0) return false;
    return !wpa_r6_list_has(off, part, "r6");
}

inline bool wpa_r6_broad() {
    static const bool on = wpa_r6_on("r6broad");
    return on;
}

inline bool wpa_r6_breakables() {
    static const bool on = wpa_r6_on("r6breakables");
    return on;
}

inline bool wpa_r6_pools() {
    static const bool on = wpa_r6_on("r6pools");
    return on;
}

inline bool wpa_r6_check() {
    static const bool on = [] {
        const char* check = std::getenv("TL_WPA_CHECK");
        return check != nullptr && *check != '\0' && std::strcmp(check, "0") != 0;
    }();
    return on;
}

/// How many round-6 CHECK differences were reported so far (the first 8 are).
inline int& wpa_r6_check_reports() {
    static int reports = 0;
    return reports;
}

inline bool wpa_r6_prof() {
    static const bool on = [] {
        const char* prof = std::getenv("TL_WPA_PROF");
        return prof != nullptr && *prof != '\0' && std::strcmp(prof, "0") != 0;
    }();
    return on;
}

inline int64_t wpa_r6_now() {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(
               std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

/// TL_WPA_PROF: what the missile step spends, summed over the calls since the last line.
struct WpaR6Prof {
    enum Part {
        kStep,         ///< step_missiles_r4 as a whole
        kGather,       ///< candidate gathers (n = gathers, units = Reachables gathered)
        kSweep,        ///< world.sweep as a whole (n = sweeps)
        kUnits,        ///< unit_collider_sweeps (n = calls)
        kBreakables,   ///< the breakable loop
        kLevelSort,    ///< sort_for_collision_by_points
        kLevelCast,    ///< pre_sorted_sphere_collision
        kHarm,         ///< harm hooks, less their regather (n = calls)
        kLayouts,      ///< place_particle_layout on hit/die (n = layouts)
        kDestroy,      ///< destroy_particle_holders from the step (n = calls)
        kAim,          ///< view_aim_node (n = calls)
        kDispose,      ///< dispose_transient_particles + flush_item_interacts at the start
        kCount
    };
    int64_t ns[kCount] = {};
    uint64_t n[kCount] = {};
    uint64_t units = 0;         ///< Reachables gathered
    uint64_t collider = 0;      ///< unit_collider_sweep calls
    uint64_t rejected = 0;      ///< ... answered by the broad phase
    uint64_t missiles = 0;      ///< missiles alive at the start of each call
    uint64_t calls = 0;
};

inline WpaR6Prof& wpa_r6_prof_data() {
    static WpaR6Prof prof;
    return prof;
}

/// Adds the time since `start` to `part` (only called when profiling).
inline void wpa_r6_prof_add(WpaR6Prof::Part part, int64_t start) {
    WpaR6Prof& p = wpa_r6_prof_data();
    p.ns[part] += wpa_r6_now() - start;
    ++p.n[part];
}

/// Times its scope into `part` when profiling; reads no clock otherwise.
struct WpaR6Span {
    WpaR6Prof::Part part;
    int64_t start;
    WpaR6Span(bool on, WpaR6Prof::Part p) : part(p), start(on ? wpa_r6_now() : -1) {}
    ~WpaR6Span() {
        if (start >= 0) wpa_r6_prof_add(part, start);
    }
    WpaR6Span(const WpaR6Span&) = delete;
    WpaR6Span& operator=(const WpaR6Span&) = delete;
};

/// One line every 150 calls: per-call milliseconds and per-call counts.
inline void wpa_r6_prof_line() {
    WpaR6Prof& p = wpa_r6_prof_data();
    if (++p.calls < 150) return;
    const double c = static_cast<double>(p.calls);
    auto ms = [&p, c](WpaR6Prof::Part part) { return static_cast<double>(p.ns[part]) / c / 1e6; };
    auto per = [c](uint64_t v) { return static_cast<double>(v) / c; };
    std::fprintf(stderr,
                 "  wpa r6: step %.3f ms, missiles %.1f | dispose %.3f | gather %.3f (%.1f x, %.0f "
                 "units) | sweep %.3f (%.1f x): units %.3f (%.0f colliders, %.0f broad-rejected), "
                 "breakables %.3f, level sort %.3f, cast %.3f | harm %.3f (%.1f x) | layouts "
                 "%.3f (%.1f) | destroy %.3f (%.1f) | aim %.3f (%.1f)\n",
                 ms(WpaR6Prof::kStep), per(p.missiles), ms(WpaR6Prof::kDispose),
                 ms(WpaR6Prof::kGather), per(p.n[WpaR6Prof::kGather]), per(p.units),
                 ms(WpaR6Prof::kSweep), per(p.n[WpaR6Prof::kSweep]), ms(WpaR6Prof::kUnits),
                 per(p.collider), per(p.rejected), ms(WpaR6Prof::kBreakables),
                 ms(WpaR6Prof::kLevelSort), ms(WpaR6Prof::kLevelCast), ms(WpaR6Prof::kHarm),
                 per(p.n[WpaR6Prof::kHarm]), ms(WpaR6Prof::kLayouts),
                 per(p.n[WpaR6Prof::kLayouts]), ms(WpaR6Prof::kDestroy),
                 per(p.n[WpaR6Prof::kDestroy]), ms(WpaR6Prof::kAim), per(p.n[WpaR6Prof::kAim]));
    p = WpaR6Prof{};
}

}  // namespace tl::core

#endif  // TL_PLATFORM_ARKOS
