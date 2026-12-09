// Torchlight (RG353V, wpb round 6): script events applied to the scene without per-blow copies of
// the unit book's stats and without whole-list walks where an index the port keeps answers the
// same; an honest `ScriptEvents` section (outermost call only) and a per-action profile.
// TL_WPB_OFF unset = on; "1" or "all" = everything off; else a comma list: "r6" turns off every
// change of this round, or a change's own tag ("r6strike", "r6lookups", "r6anim", "r6scope").
// A change that is off runs exactly today's code. Every answer is read once (function statics).
// TL_WPB_CHECK=1: the new lookups also run today's and log any difference (ERROR).
// TL_WPB_PROF=1: per ScriptAction, count and exclusive microseconds of apply_script_events,
// logged every 2000 outermost calls (top 10 by time). No clock is read when it is unset.
#pragma once

#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <optional>

namespace tl::core {

inline bool wpb_r6_on(const char* part) {
    const char* off = std::getenv("TL_WPB_OFF");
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

/// The Strike/Kill paths hold the unit book's stats (and the player's) by reference instead of
/// copying the whole `UnitStats` per blow (the book changes only at a level's load).
inline bool wpb_r6_strike() {
    static const bool on = wpb_r6_on("r6strike");
    return on;
}

/// A unit's node position and a struck unit's name through `scene_units_by_node` (the port's
/// own index of `scene_units`, in the multimap's order) and the spawned lists, not a walk of
/// every placed unit.
inline bool wpb_r6_lookups() {
    static const bool on = wpb_r6_on("r6lookups");
    return on;
}

/// Animation: one walk of the unit's entries up to the first with the event's node, not two
/// whole walks.
inline bool wpb_r6_anim() {
    static const bool on = wpb_r6_on("r6anim");
    return on;
}

/// `Section::ScriptEvents` times the outermost apply_script_events call only (nested calls were
/// counted twice). Measurement only.
inline bool wpb_r6_scope() {
    static const bool on = wpb_r6_on("r6scope");
    return on;
}

inline bool wpb_r6_flag(const char* name) {
    const char* v = std::getenv(name);
    return v != nullptr && v[0] == '1' && v[1] == '\0';
}

inline bool wpb_r6_check() {
    static const bool on = wpb_r6_flag("TL_WPB_CHECK");
    return on;
}

inline bool wpb_r6_prof() {
    static const bool on = wpb_r6_flag("TL_WPB_PROF");
    return on;
}

/// `ref` itself when on; a copy of it (today's code) when off.
template <typename T>
const T& wpb_r6_hold(bool on, const T& ref, std::optional<T>& copy) {
    if (on) return ref;
    copy.emplace(ref);
    return *copy;
}

/// Whether `w.scene_units_by_node` is current: when an entry was added or erased since its last
/// build (`scene_units_changed`), the port's own `scene_unit_of` rebuilds it (any machine with
/// nodes; the main script's always has them). False only if it could not, and the caller then
/// walks `scene_units` as today.
template <typename W>
bool wpb_r6_units_by_node_ready(W& w) {
    if (w.scene_units_changed) (void)w.scene_unit_of(&w.script, 0);
    return !w.scene_units_changed;
}

/// Calls of the check that disagreed, for the log line.
inline uint32_t& wpb_r6_mismatches() {
    static uint32_t n = 0;
    return n;
}

}  // namespace tl::core
