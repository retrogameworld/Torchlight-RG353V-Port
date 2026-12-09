"""wpc round 6 (RG353V): the particle lists' destruction at the cost of the holders going, with
identical results. Switch: core/wpc_r6_switch.h (TL_WPC_OFF tags r6index, r6holders; 'r6' = all
of this round; TL_WPC_CHECK=1 compares with the upstream way; TL_WPC_PROF=1 logs the times).

r6index:   destroy_particle_holders drops the going systems' entries from `particle_index` (before
           they are moved or destroyed) and moves every later position down by the number of
           going positions below it, in all four maps, instead of marking the index stale: the
           next lookup no longer rebuilds the whole index. A stale index stays stale.
r6holders: the going positions come from the index's holder lists (each re-tested the upstream
           way: a running system whose holder is going); the `Cached` placement test is answered
           only for the placements of going systems (all of the placement's holders going);
           the compaction starts at the first going position and keeps the order.
Everything inside #if defined(TL_PLATFORM_ARKOS); with the tags off the upstream code runs.
Applied after the shared mods; every anchor matches once in that tree.
"""
from _modlib import edit

PL = "src/render/renderer_particle_lists.cpp"

# ================================================================ includes and helpers
edit(PL,
     '#include "render/renderer_impl.h"\n'
     "\n"
     "namespace tl::render {\n",
     r'''#include "render/renderer_impl.h"

#if defined(TL_PLATFORM_ARKOS)
#include "core/log.h"
#include "core/wpc_r6_switch.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#endif

namespace tl::render {

#if defined(TL_PLATFORM_ARKOS)
namespace {

using tl::core::wpc_r6_check;
using tl::core::wpc_r6_holders;
using tl::core::wpc_r6_index;
using tl::core::wpc_r6_prof;

/// wpc r6: what TL_WPC_PROF=1 sums between two log lines, and TL_WPC_CHECK's findings.
struct WpcR6Stats {
    uint64_t alive_ns = 0;
    uint64_t alive_calls = 0;
    uint64_t destroy_ns = 0;
    uint64_t destroy_calls = 0;
    uint64_t place_ns = 0;
    uint64_t compact_ns = 0;
    uint64_t forget_ns = 0;
    uint64_t nodes_ns = 0;
    uint64_t rebuilds = 0;
    uint64_t in_place = 0;
    uint64_t full_walks = 0;
    uint64_t holders = 0;
    uint64_t systems = 0;
    uint64_t check_bad = 0;
    uint64_t check_logged = 0;
};

WpcR6Stats& wpc6() {
    static WpcR6Stats stats;
    return stats;
}

uint64_t wpc6_now() {
    return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(
                                     std::chrono::steady_clock::now().time_since_epoch())
                                     .count());
}

/// TL_WPC_CHECK: one difference, the first 8 logged.
void wpc6_report(const char* what, size_t have, size_t want) {
    WpcR6Stats& st = wpc6();
    ++st.check_bad;
    if (st.check_logged >= 8) return;
    ++st.check_logged;
    TL_LOG_WARN("wpc r6 check: %s (have %zu, upstream %zu)", what, have, want);
    std::fprintf(stderr, "wpc r6 check: %s (have %zu, upstream %zu)\n", what, have, want);
}

/// particle_index_add's entries of system `i`, into `index`.
void wpc6_put(ParticleIndex& index, const ParticleSystem& system, size_t i) {
    const auto put = [i](std::vector<size_t>& list) {
        list.insert(std::lower_bound(list.begin(), list.end(), i), i);
    };
    put(index.by_owner[{system.owner_nodes, system.owner}]);
    if (system.wrapper) {
        put(index.wrapper_by_node[{system.node_owner, system.node}]);
        put(index.wrappers_in[system.node_owner]);
    }
    if (const Ogre::SceneNode* holder = system.holder()) put(index.by_holder[holder]);
}

/// `i` out of the list at `key`; a list left empty loses its key, as a full rebuild has none
/// (every reader finds a missing key and an empty list alike).
template <class Map, class Key>
void wpc6_drop(Map& map, const Key& key, size_t i) {
    const auto found = map.find(key);
    if (found == map.end()) return;
    std::vector<size_t>& list = found->second;
    const auto at = std::lower_bound(list.begin(), list.end(), i);
    if (at != list.end() && *at == i) list.erase(at);
    if (list.empty()) map.erase(found);
}

/// particle_index_remove's entries of system `i`, out of `index`.
void wpc6_unput(ParticleIndex& index, const ParticleSystem& system, size_t i) {
    wpc6_drop(index.by_owner, ParticleIndex::Key{system.owner_nodes, system.owner}, i);
    if (system.wrapper) {
        wpc6_drop(index.wrapper_by_node, ParticleIndex::Key{system.node_owner, system.node}, i);
        wpc6_drop(index.wrappers_in, static_cast<const void*>(system.node_owner), i);
    }
    if (const Ogre::SceneNode* holder = system.holder()) {
        wpc6_drop(index.by_holder, static_cast<const void*>(holder), i);
    }
}

/// Each map's positions after the compaction: down by how many of `gone` (ascending, none of
/// them listed any more) lay below. Monotone, so every list stays ascending.
template <class Map>
void wpc6_shift(Map& map, const std::vector<size_t>& gone) {
    const size_t first = gone.front();
    for (auto& entry : map) {
        std::vector<size_t>& list = entry.second;
        size_t g = 0;
        for (auto it = std::upper_bound(list.begin(), list.end(), first); it != list.end(); ++it) {
            while (g < gone.size() && gone[g] < *it) ++g;
            *it -= g;
        }
    }
}

/// TL_WPC_CHECK: `have` against a full rebuild's `want`, keys and lists (empty lists = none).
template <class Map>
void wpc6_compare(const char* name, const Map& have, const Map& want) {
    char what[96];
    for (const auto& entry : have) {
        if (entry.second.empty()) continue;
        const auto found = want.find(entry.first);
        if (found == want.end()) {
            std::snprintf(what, sizeof what, "%s: a key a rebuild has not", name);
            wpc6_report(what, entry.second.size(), 0);
        } else if (found->second != entry.second) {
            std::snprintf(what, sizeof what, "%s: a list differs", name);
            wpc6_report(what, entry.second.size(), found->second.size());
        }
    }
    for (const auto& entry : want) {
        const auto found = have.find(entry.first);
        if (found == have.end() || found->second.empty()) {
            std::snprintf(what, sizeof what, "%s: a key missing", name);
            wpc6_report(what, 0, entry.second.size());
        }
    }
}

/// TL_WPC_CHECK: the index fixed in place against one built the upstream way.
void wpc6_check_index(const ParticleIndex& index, const std::vector<ParticleSystem>& systems) {
    ParticleIndex fresh;
    fresh.stale = false;
    for (size_t i = 0; i < systems.size(); ++i) wpc6_put(fresh, systems[i], i);
    wpc6_compare("by_owner", index.by_owner, fresh.by_owner);
    wpc6_compare("wrapper_by_node", index.wrapper_by_node, fresh.wrapper_by_node);
    wpc6_compare("wrappers_in", index.wrappers_in, fresh.wrappers_in);
    wpc6_compare("by_holder", index.by_holder, fresh.by_holder);
}

/// TL_WPC_PROF: one line every 150 transient asks, the sums reset.
void wpc6_log() {
    WpcR6Stats& st = wpc6();
    if (st.alive_calls < 150) return;
    const double asks = static_cast<double>(st.alive_calls);
    const double destroys = st.destroy_calls > 0 ? static_cast<double>(st.destroy_calls) : 1.0;
    TL_LOG_INFO("  wpc r6: ask %.3f ms x%llu; destroy %.3f ms x%llu (placement %.3f, compact+index "
                "%.3f, forget %.3f, park+nodes %.3f); per ask: %.2f destroys, %.1f holders, %.1f "
                "systems; %llu full rebuilds, %llu in place, %llu full walks; check: %llu bad",
                static_cast<double>(st.alive_ns) / asks * 1e-6,
                static_cast<unsigned long long>(st.alive_calls),
                static_cast<double>(st.destroy_ns) / destroys * 1e-6,
                static_cast<unsigned long long>(st.destroy_calls),
                static_cast<double>(st.place_ns) / destroys * 1e-6,
                static_cast<double>(st.compact_ns) / destroys * 1e-6,
                static_cast<double>(st.forget_ns) / destroys * 1e-6,
                static_cast<double>(st.nodes_ns) / destroys * 1e-6,
                static_cast<double>(st.destroy_calls) / asks,
                static_cast<double>(st.holders) / asks, static_cast<double>(st.systems) / asks,
                static_cast<unsigned long long>(st.rebuilds),
                static_cast<unsigned long long>(st.in_place),
                static_cast<unsigned long long>(st.full_walks),
                static_cast<unsigned long long>(st.check_bad));
    const uint64_t bad = st.check_bad;
    const uint64_t logged = st.check_logged;
    st = WpcR6Stats{};
    st.check_bad = bad;
    st.check_logged = logged;
}

}  // namespace
#endif
''')

# ================================================================ full rebuilds counted
edit(PL,
     "    particle_index.stale = false;\n"
     "    for (size_t i = 0; i < particle_systems.size(); ++i) particle_index_add(i);\n",
     r'''    particle_index.stale = false;
#if defined(TL_PLATFORM_ARKOS)
    if (wpc_r6_prof()) ++wpc6().rebuilds;
#endif
    for (size_t i = 0; i < particle_systems.size(); ++i) particle_index_add(i);
''')

# ================================================================ r6holders / r6index
edit(PL,
     "    if (going.empty()) {\n"
     "        holders.clear();\n"
     "        return;\n"
     "    }\n"
     "    // A `Cached` placement taken down whole is kept for its file's next (`unpark_particle`).\n",
     r'''    if (going.empty()) {
        holders.clear();
        return;
    }
#if defined(TL_PLATFORM_ARKOS)
    // Torchlight (RG353V, wpc r6holders / r6index): the same destruction at the cost of the
    // holders going rather than of the level (core/wpc_r6_switch.h).
    if (wpc_r6_holders() || wpc_r6_index()) {
        const bool prof = wpc_r6_prof();
        const bool check = wpc_r6_check();
        const bool by_index = wpc_r6_holders();
        WpcR6Stats& st = wpc6();
        const uint64_t t0 = prof ? wpc6_now() : 0;
        const bool indexed = !particle_index.stale;
        // Upstream's test of a system the holders take down.
        const auto goes_at = [this, &going](size_t i) {
            const ParticleSystem& system = particle_systems[i];
            return system.pu.system != nullptr && going.count(system.holder()) != 0;
        };
        // The going positions, ascending: from the holders' lists while the index is up to date
        // (a system is listed under the node its drawable hangs from, which never changes but
        // to none), each tested as upstream tests it; else every system.
        std::vector<size_t> gone;
        if (indexed && by_index) {
            for (const Ogre::SceneNode* holder : going) {
                const auto found = particle_index.by_holder.find(holder);
                if (found == particle_index.by_holder.end()) continue;
                for (const size_t i : found->second) {
                    if (goes_at(i)) gone.push_back(i);
                }
            }
            std::sort(gone.begin(), gone.end());
            gone.erase(std::unique(gone.begin(), gone.end()), gone.end());
            if (check) {
                std::vector<size_t> all;
                for (size_t i = 0; i < particle_systems.size(); ++i) {
                    if (goes_at(i)) all.push_back(i);
                }
                if (all != gone) wpc6_report("going systems differ from a full walk", gone.size(), all.size());
            }
        } else {
            if (prof) ++st.full_walks;
            for (size_t i = 0; i < particle_systems.size(); ++i) {
                if (goes_at(i)) gone.push_back(i);
            }
        }
        // A `Cached` placement taken down whole is kept for its file's next (`unpark_particle`).
        // Only going systems' placements are read below. Each system of a placement hangs from
        // one of its holders (register_cparticle takes the systems on `holders`, and
        // remember_parkable keeps those same holders), so the placement goes whole when all of
        // its holders go - parkable_placements' answer for each of those ids.
        std::map<uint32_t, bool> whole;
        if (by_index) {
            for (const size_t i : gone) {
                const uint32_t id = particle_systems[i].cparticle;
                if (id == 0 || whole.count(id) != 0) continue;
                const auto placed = placed_particles.find(id);
                if (placed == placed_particles.end() || placed->second.file.empty()) continue;
                bool all = true;
                for (const Ogre::SceneNode* holder : placed->second.holders) {
                    if (going.count(holder) == 0) {
                        all = false;
                        break;
                    }
                }
                whole.emplace(id, all);
            }
            if (check) {
                const std::map<uint32_t, bool> upstream = parkable_placements(going);
                for (const size_t i : gone) {
                    const uint32_t id = particle_systems[i].cparticle;
                    const auto mine = whole.find(id);
                    const auto theirs = upstream.find(id);
                    const bool a = mine != whole.end() && mine->second;
                    const bool b = theirs != upstream.end() && theirs->second;
                    if (a != b) wpc6_report("a placement's whole test differs", a ? 1 : 0, b ? 1 : 0);
                }
            }
        } else {
            whole = parkable_placements(going);
        }
        const uint64_t t1 = prof ? wpc6_now() : 0;
        std::map<uint32_t, ParkedParticle> parking;
        if (!gone.empty()) {
            const bool in_place = indexed && wpc_r6_index();
            // Their entries out while their positions and keys still stand.
            if (in_place) {
                for (const size_t i : gone) wpc6_unput(particle_index, particle_systems[i], i);
            }
            for (const size_t i : gone) {
                ParticleSystem& system = particle_systems[i];
                const auto park = whole.find(system.cparticle);
                if (park != whole.end() && park->second) {
                    stop_torchlight_particle(system.pu);
                    parking[system.cparticle].systems.push_back(std::move(system));
                    continue;
                }
                // The holder is the system's own node, destroyed below.
                system.pu.node = nullptr;
                destroy_torchlight_particle(scene, system.pu);
            }
            // The rest moved down in order (their order is the update and draw order).
            size_t kept = gone.front();
            size_t g = 0;
            for (size_t i = gone.front(); i < particle_systems.size(); ++i) {
                if (g < gone.size() && gone[g] == i) {
                    ++g;
                    continue;
                }
                if (kept != i) particle_systems[kept] = std::move(particle_systems[i]);
                ++kept;
            }
            particle_systems.resize(kept);
            if (in_place) {
                wpc6_shift(particle_index.by_owner, gone);
                wpc6_shift(particle_index.wrapper_by_node, gone);
                wpc6_shift(particle_index.wrappers_in, gone);
                wpc6_shift(particle_index.by_holder, gone);
                if (prof) ++st.in_place;
                if (check) wpc6_check_index(particle_index, particle_systems);
            } else {
                particle_index.stale = true;
            }
        }
        const uint64_t t2 = prof ? wpc6_now() : 0;
        park_placements(parking);
        const uint64_t t3 = prof ? wpc6_now() : 0;
        forget_slot_particles(going);
        forget_particle_nodes(going);
        const uint64_t t4 = prof ? wpc6_now() : 0;
        for (Ogre::SceneNode* holder : holders) {
            if (holder == nullptr || going.erase(holder) == 0) continue;
            scripted_scene_nodes.erase(holder);
            if (parked_holders.count(holder) == 0) scene->destroySceneNode(holder);
        }
        holders.clear();
        if (prof) {
            const uint64_t t5 = wpc6_now();
            ++st.destroy_calls;
            st.destroy_ns += t5 - t0;
            st.place_ns += t1 - t0;
            st.compact_ns += t2 - t1;
            st.forget_ns += t4 - t3;
            st.nodes_ns += (t3 - t2) + (t5 - t4);
            st.systems += gone.size();
        }
        return;
    }
#endif
    // A `Cached` placement taken down whole is kept for its file's next (`unpark_particle`).
''')

# holders counted for the log (upstream and r6 paths alike)
edit(PL,
     "    std::set<const Ogre::SceneNode*> going;\n"
     "    for (Ogre::SceneNode* holder : holders) {\n"
     "        if (holder != nullptr) going.insert(holder);\n"
     "    }\n",
     r'''    std::set<const Ogre::SceneNode*> going;
    for (Ogre::SceneNode* holder : holders) {
        if (holder != nullptr) going.insert(holder);
    }
#if defined(TL_PLATFORM_ARKOS)
    if (wpc_r6_prof()) wpc6().holders += going.size();
#endif
''')

# ================================================================ view_transients_alive timed
edit(PL,
     "    alive.assign(lists.size(), 0);\n"
     "    ensure_particle_index();\n",
     r'''#if defined(TL_PLATFORM_ARKOS)
    const uint64_t wpc_t0 = wpc_r6_prof() ? wpc6_now() : 0;
#endif
    alive.assign(lists.size(), 0);
    ensure_particle_index();
''')

edit(PL,
     "                if (running) alive[i] = 1;\n"
     "            }\n"
     "        }\n"
     "    }\n"
     "}\n",
     r'''                if (running) alive[i] = 1;
            }
        }
    }
#if defined(TL_PLATFORM_ARKOS)
    if (wpc_r6_prof()) {
        WpcR6Stats& st = wpc6();
        st.alive_ns += wpc6_now() - wpc_t0;
        ++st.alive_calls;
        wpc6_log();
    }
#endif
}
''')
