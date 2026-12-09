// Torchlight (RG353V, wpc round 6): the A/B switch of the particle lists' destruction
// (render/renderer_particle_lists.cpp). Every part gives the game exactly upstream's results.
//   r6index   destroy_particle_holders fixes `particle_index` in place (the going systems'
//             entries dropped, every later position moved down) instead of marking it stale,
//             so the next lookup does not rebuild the whole index.
//   r6holders destroy_particle_holders finds the going systems through the index's holder
//             lists, answers the `Cached` placement test only for the placements of those
//             systems, and compacts `particle_systems` from the first going position on.
//   r6spread  reserved (not implemented this round: holding dead transient lists a few frames
//             longer could not be proven invisible to script lookups; see the round-6 report).
// TL_WPC_OFF unset = on; "1" or "all" = everything off; else a comma list: "r6" turns off every
// part of this round, or a part's own tag ("r6index", "r6holders"). Earlier rounds' parsers
// ignore these tags, and this one ignores theirs. Off = exactly today's code.
//   TL_WPC_CHECK=1  each destruction also works the upstream way into temporaries and compares
//                   (index maps against a full rebuild, going positions against a full walk,
//                   the placement booleans against parkable_placements); the first differences
//                   are logged (TL_LOG_WARN and stderr).
//   TL_WPC_PROF=1   a line every 150 transient asks: time per ask and per destruction, its parts,
//                   full index rebuilds. No clock is read when off.
// Every answer is read once (function statics): no getenv per frame.
#pragma once

#include <cstdlib>
#include <cstring>

namespace tl::core {

inline bool wpc_r6_on(const char* part) {
    const char* off = std::getenv("TL_WPC_OFF");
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

/// The index fixed in place after a destruction instead of rebuilt.
inline bool wpc_r6_index() {
    static const bool on = wpc_r6_on("r6index");
    return on;
}

/// A destruction's cost proportional to the holders going.
inline bool wpc_r6_holders() {
    static const bool on = wpc_r6_on("r6holders");
    return on;
}

/// Reserved: dead transient lists released on a budget. Not implemented; always off.
inline bool wpc_r6_spread() { return false; }

inline bool wpc_r6_flag(const char* name) {
    const char* v = std::getenv(name);
    return v != nullptr && *v != '\0' && std::strcmp(v, "0") != 0;
}

inline bool wpc_r6_check() {
    static const bool on = wpc_r6_flag("TL_WPC_CHECK");
    return on;
}

inline bool wpc_r6_prof() {
    static const bool on = wpc_r6_flag("TL_WPC_PROF");
    return on;
}

}  // namespace tl::core
