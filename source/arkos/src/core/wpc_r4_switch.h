// Torchlight (RG353V, wpc round 4): the A/B switch of the AI's near-list snapshot and the
// moved (not copied) script events.
// TL_WPC_OFF unset = on; "1" or "all" = everything off; else a comma list: "r4" turns off every
// part of this round, or a part's own tag ("r4ai", "r4events"). Earlier rounds' parsers ignore
// these tags, and this one ignores theirs.
// TL_WPC_CHECK=1 (as round 3): each part also runs the upstream path and reports the first 8
// differences.
// Every answer is read once (function statics): no getenv per call.
#pragma once

#include <atomic>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <utility>

namespace tl::core {

inline bool wpc_r4_on(const char* part) {
    const char* off = std::getenv("TL_WPC_OFF");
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

inline bool wpc_r4_check() {
    static const bool on = [] {
        const char* check = std::getenv("TL_WPC_CHECK");
        return check != nullptr && *check != '\0' && std::strcmp(check, "0") != 0;
    }();
    return on;
}

/// 'r4ai': the level's near list (`near_list_order()`) kept as a snapshot between calls.
inline bool wpc_r4_ai() {
    static const bool on = wpc_r4_on("r4ai");
    return on;
}

/// 'r4events': a script event built for the outbox is moved into it, not copied.
inline bool wpc_r4_events() {
    static const bool on = wpc_r4_on("r4events");
    return on;
}

/// The first few check differences are logged; all are counted.
inline bool wpc_r4_mismatch() {
    static unsigned long long count = 0;
    return ++count <= 8;
}

/// 'r4ai': bumped wherever a machine's near-list inputs change (`character_order_`,
/// `character_stamps_`, `player_stamp_`): a kept snapshot of an older epoch is made again.
inline std::atomic<uint64_t>& wpc_r4_near_epoch() {
    static std::atomic<uint64_t> epoch{0};
    return epoch;
}

inline void wpc_r4_near_bump() { wpc_r4_near_epoch().fetch_add(1, std::memory_order_relaxed); }

/// 'r4events': `out.push_back(e)` for an event `e` not read again: moved when the part is on.
template <class Out, class Event>
inline void wpc_r4_emit(Out& out, Event& e) {
    if (wpc_r4_events()) {
        out.push_back(std::move(e));
    } else {
        out.push_back(e);
    }
}

}  // namespace tl::core
