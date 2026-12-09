"""wpb round 6 (ArkOS speed): script events applied to the scene (render/renderer_player.cpp
apply_script_events) without per-blow copies of the unit book's stats, without whole-list walks
where the port's own index answers the same, an honest ScriptEvents section and a per-action
profile. Tags (TL_WPB_OFF=<comma list>; "r6" = all of this round; "1"/"all" = every wpb round):
  r6strike   Strike / Kill / hurt_unit / unit_use_target / show_player_blow / drop_death_loot_at:
             the stats of the book (and the player's) held by reference, not copied.
  r6lookups  World::unit_node_position and the struck unit's name through scene_units_by_node
             (rebuilt by the port's own scene_unit_of when scene_units changed) and the spawned
             lists, instead of a walk of every placed unit.
  r6anim     Animation: the second walk of a name's units starts at the first with the node.
  r6scope    Section::ScriptEvents times the outermost call only (nested calls counted twice).
TL_WPB_CHECK=1 runs today's lookups beside the new ones and logs any difference.
TL_WPB_PROF=1: '  wpb r6: Strike n=.. us=.., ...' every 2000 outermost calls (exclusive time).
Overlay: arkos-wip/wpb/src/core/wpb_r6_switch.h."""
import re

from _modlib import ROOT
from _modlib import edit as _edit


def edit(rel, old, new):
    """_modlib.edit, skipped when the new text is there already (a second run changes nothing)."""
    if new in (ROOT / rel).read_text(encoding="utf-8"):
        return
    _edit(rel, old, new)

RP = "src/render/renderer_player.cpp"
RC = "src/render/renderer_combat.cpp"
WC = "src/core/world_combat.cpp"
WE = "src/core/world_effects.cpp"

A = "#if defined(TL_PLATFORM_ARKOS)\n"
E = "#endif\n"

# The ScriptAction names, read from the tree's own enum (the profile's table).
_enum = (ROOT / "src/core/script_event.h").read_text(encoding="utf-8")
_body = _enum[_enum.index("enum class ScriptAction {"):]
_body = _body[:_body.index("};")]
NAMES = re.findall(r"^\s+([A-Z][A-Za-z0-9]*)\s*[,=]", _body, re.M)
if not NAMES:
    raise SystemExit("wpb.py: ScriptAction enumerators not found")
LAST = NAMES[-1]
NAME_TABLE = "".join(f'    "{n}",\n' for n in NAMES)

# --- renderer_player.cpp: includes -------------------------------------------------------------
edit(RP, """#include "core/section_profile.h"
#include "render/renderer_impl.h"
#include "render/unit_opacity.h"
""", """#include "core/section_profile.h"
#include "render/renderer_impl.h"
#include "render/unit_opacity.h"
#if defined(TL_PLATFORM_ARKOS)
#include "core/wpb_r6_switch.h"

#include <algorithm>
#include <cstdio>
#include <optional>
#endif
""")

# --- renderer_player.cpp: the profile, the outermost scope, the struck unit's name ---------------
PROF = A + """namespace {

// PORT (ArkOS speed, wpb r6): apply_script_events' nesting depth (always kept) and the per-action
// profile (TL_WPB_PROF=1). An event's exclusive time is its own less the nested
// apply_script_events calls made while it ran (each adds its whole time to the slot of the
// depth it was called from).
constexpr size_t kWpbActions = static_cast<size_t>(tl::core::ScriptAction::""" + LAST + """) + 1;
const char* const kWpbActionNames[] = {
""" + NAME_TABLE + """};
static_assert(sizeof(kWpbActionNames) / sizeof(kWpbActionNames[0]) == kWpbActions,
              "wpb r6: the ScriptAction names are out of step with the enum");
constexpr int kWpbDepths = 64;

struct WpbR6Prof {
    int depth = 0;
    uint64_t ns[kWpbActions] = {};
    uint64_t n[kWpbActions] = {};
    uint64_t nested[kWpbDepths] = {};
    uint64_t outer_calls = 0;
};

WpbR6Prof& wpb_r6_state() {
    static WpbR6Prof state;
    return state;
}

uint64_t wpb_r6_now() {
    return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(
                                     std::chrono::steady_clock::now().time_since_epoch())
                                     .count());
}

void wpb_r6_report(WpbR6Prof& p) {
    size_t order[kWpbActions];
    for (size_t i = 0; i < kWpbActions; ++i) order[i] = i;
    std::stable_sort(order, order + kWpbActions,
                     [&p](size_t a, size_t b) { return p.ns[a] > p.ns[b]; });
    uint64_t total = 0;
    for (size_t i = 0; i < kWpbActions; ++i) total += p.ns[i];
    char line[768];
    int at = std::snprintf(line, sizeof line, "  wpb r6: %llu calls, %llu us:",
                           static_cast<unsigned long long>(p.outer_calls),
                           static_cast<unsigned long long>(total / 1000));
    for (size_t k = 0; k < 10 && k < kWpbActions && at > 0 && at < static_cast<int>(sizeof line);
         ++k) {
        const size_t a = order[k];
        if (p.n[a] == 0) break;
        at += std::snprintf(line + at, sizeof line - static_cast<size_t>(at), " %s n=%llu us=%llu,",
                            kWpbActionNames[a], static_cast<unsigned long long>(p.n[a]),
                            static_cast<unsigned long long>(p.ns[a] / 1000));
    }
    TL_LOG_INFO("%s", line);
    if (tl::core::wpb_r6_check()) {
        TL_LOG_INFO("  wpb r6 check: %u mismatch(es) so far", tl::core::wpb_r6_mismatches());
    }
    for (size_t i = 0; i < kWpbActions; ++i) {
        p.ns[i] = 0;
        p.n[i] = 0;
    }
}

// One apply_script_events call: the depth, the ScriptEvents section (outermost only unless
// r6scope is off), and its time for the event that made it when profiling.
class WpbR6Call {
public:
    WpbR6Call() : prof_(tl::core::wpb_r6_prof()) {
        WpbR6Prof& p = wpb_r6_state();
        outer_ = p.depth == 0;
        ++p.depth;
        if (outer_ || !tl::core::wpb_r6_scope()) scope_.emplace(tl::core::Section::ScriptEvents);
        if (prof_) t0_ = wpb_r6_now();
    }
    ~WpbR6Call() {
        WpbR6Prof& p = wpb_r6_state();
        --p.depth;
        if (!prof_) return;
        if (p.depth > 0) {
            p.nested[p.depth < kWpbDepths ? p.depth : kWpbDepths - 1] += wpb_r6_now() - t0_;
        }
        if (outer_ && ++p.outer_calls % 2000 == 0) wpb_r6_report(p);
    }
    WpbR6Call(const WpbR6Call&) = delete;
    WpbR6Call& operator=(const WpbR6Call&) = delete;

private:
    bool prof_;
    bool outer_ = false;
    uint64_t t0_ = 0;
    std::optional<tl::core::SectionScope> scope_;
};

// One event of the call: its exclusive time under its action (TL_WPB_PROF=1 only).
class WpbR6Event {
public:
    explicit WpbR6Event(tl::core::ScriptAction action) : on_(tl::core::wpb_r6_prof()) {
        if (!on_) return;
        WpbR6Prof& p = wpb_r6_state();
        slot_ = p.depth < kWpbDepths ? p.depth : kWpbDepths - 1;
        p.nested[slot_] = 0;
        action_ = static_cast<size_t>(action);
        t0_ = wpb_r6_now();
    }
    ~WpbR6Event() {
        if (!on_) return;
        WpbR6Prof& p = wpb_r6_state();
        const uint64_t spent = wpb_r6_now() - t0_;
        const uint64_t inner = p.nested[slot_];
        if (action_ < kWpbActions) {
            p.ns[action_] += spent > inner ? spent - inner : 0;
            ++p.n[action_];
        }
    }
    WpbR6Event(const WpbR6Event&) = delete;
    WpbR6Event& operator=(const WpbR6Event&) = delete;

private:
    bool on_;
    int slot_ = 0;
    size_t action_ = 0;
    uint64_t t0_ = 0;
};

// The struck unit's name as Strike finds it today: the last placed unit on the node, overridden
// by the last spawned one with that id. r6lookups: the spawned lists first (a match there wins
// whatever the placed walk would say), and the placed walk only when the port's index says some
// placed unit stands on the node.
template <typename R>
std::string wpb_r6_struck_unit(R& r, int64_t target) {
    const auto today = [&r, target] {
        std::string unit;
        for (const auto& entry : r.scene_units) {
            if (entry.second.node == target) unit = entry.first;
        }
        for (const auto& owner_entry : r.spawned) {
            for (const auto& made : owner_entry.second) {
                if (made.id == target) unit = made.unit;
            }
        }
        return unit;
    };
    if (!tl::core::wpb_r6_lookups()) return today();
    const std::string* spawned = nullptr;
    for (const auto& owner_entry : r.spawned) {
        for (const auto& made : owner_entry.second) {
            if (made.id == target) spawned = &made.unit;
        }
    }
    std::string unit;
    if (spawned != nullptr) {
        unit = *spawned;
    } else {
        bool placed = true;
        if (tl::core::wpb_r6_units_by_node_ready(r)) {
            const auto listed = r.scene_units_by_node.find(target);
            placed = listed != r.scene_units_by_node.end() && !listed->second.empty();
        }
        if (placed) {
            for (const auto& entry : r.scene_units) {
                if (entry.second.node == target) unit = entry.first;
            }
        }
    }
    if (tl::core::wpb_r6_check()) {
        const std::string old = today();
        if (old != unit) {
            ++tl::core::wpb_r6_mismatches();
            std::fprintf(stderr, "wpb r6 check: struck unit %lld is '%s', today '%s'\\n",
                         static_cast<long long>(target), unit.c_str(), old.c_str());
        }
    }
    return unit;
}

}  // namespace
""" + E + "\n"

edit(RP, """void Renderer::Impl::apply_script_events(const std::vector<tl::core::ScriptEvent>& events,
                                         NodeMap& nodes) {
    using tl::core::ScriptAction;
    const tl::core::SectionScope timed(tl::core::Section::ScriptEvents);

    for (const tl::core::ScriptEvent& event : events) {
        const auto range = nodes.equal_range(event.node_id);
""", PROF + """void Renderer::Impl::apply_script_events(const std::vector<tl::core::ScriptEvent>& events,
                                         NodeMap& nodes) {
    using tl::core::ScriptAction;
""" + A + """    const WpbR6Call wpb_call;

    for (const tl::core::ScriptEvent& event : events) {
        const WpbR6Event wpb_event(event.action);
#else
    const tl::core::SectionScope timed(tl::core::Section::ScriptEvents);

    for (const tl::core::ScriptEvent& event : events) {
""" + E + """        const auto range = nodes.equal_range(event.node_id);
""")

# --- renderer_player.cpp: Animation, r6anim ----------------------------------------------------
edit(RP, """                bool one_only = false;
                if (event.node_id != 0) {
                    for (auto it = units.first; it != units.second; ++it) {
                        if (it->second.node == event.node_id) one_only = true;
                    }
                }

                size_t reached = 0;
                for (auto it = units.first; it != units.second; ++it) {
                    if (one_only && it->second.node != event.node_id) continue;
""", A + """                // PORT (ArkOS speed, wpb r6anim): the first entry with the node ends the
                // first walk, and the second starts there (the ones before it are skipped by
                // the node test either way).
                bool one_only = false;
                auto wpb_from = units.first;
                if (event.node_id != 0) {
                    if (tl::core::wpb_r6_anim()) {
                        for (auto it = units.first; it != units.second; ++it) {
                            if (it->second.node == event.node_id) {
                                one_only = true;
                                wpb_from = it;
                                break;
                            }
                        }
                    } else {
                        for (auto it = units.first; it != units.second; ++it) {
                            if (it->second.node == event.node_id) one_only = true;
                        }
                    }
                }

                size_t reached = 0;
                for (auto it = wpb_from; it != units.second; ++it) {
#else
                bool one_only = false;
                if (event.node_id != 0) {
                    for (auto it = units.first; it != units.second; ++it) {
                        if (it->second.node == event.node_id) one_only = true;
                    }
                }

                size_t reached = 0;
                for (auto it = units.first; it != units.second; ++it) {
""" + E + """                    if (one_only && it->second.node != event.node_id) continue;
""")

# --- renderer_player.cpp: Strike, r6strike + r6lookups -------------------------------------------
STRIKE_OLD_HEAD = """                const tl::core::UnitStats attacker = stats_for_unit(event.unit);
                const std::string who =
                    attacker.display_name.empty() ? event.unit : attacker.display_name;
                strike_interrupt(event);
"""
STRIKE_NEW_HEAD = A + """                // PORT (ArkOS speed, wpb r6strike): the book's stats and the name held, not
                // copied (the book changes only when a level loads its units).
                const bool wpb_strike = tl::core::wpb_r6_strike();
                std::optional<tl::core::UnitStats> wpb_attacker_copy;
                const tl::core::UnitStats& attacker =
                    tl::core::wpb_r6_hold(wpb_strike, stats_for_unit(event.unit), wpb_attacker_copy);
                std::optional<std::string> wpb_who_copy;
                const std::string& who = tl::core::wpb_r6_hold(
                    wpb_strike, attacker.display_name.empty() ? event.unit : attacker.display_name,
                    wpb_who_copy);
#else
                const tl::core::UnitStats attacker = stats_for_unit(event.unit);
                const std::string who =
                    attacker.display_name.empty() ? event.unit : attacker.display_name;
#endif
                strike_interrupt(event);
"""
edit(RP, STRIKE_OLD_HEAD, STRIKE_NEW_HEAD)

edit(RP, """                        tl::core::UnitStats victim = player_stats;
                        CharacterRef struck;
                        if (event.target_node != 0) {
                            tl::core::LevelScript* of = event.target_machine != nullptr
                                                            ? event.target_machine
                                                            : script_owning(event.target_node);
                            victim = stats_for_unit(of != nullptr ? of->unit_of(event.target_node)
                                                                  : std::string());
                            struck = character_ref(event.target_node, of);
                        }
""", A + """                        // r6strike: the player's stats or the book's, held (neither changes
                        // before the last read below: both are written only at a load).
                        const tl::core::UnitStats* wpb_victim = &player_stats;
                        CharacterRef struck;
                        if (event.target_node != 0) {
                            tl::core::LevelScript* of = event.target_machine != nullptr
                                                            ? event.target_machine
                                                            : script_owning(event.target_node);
                            wpb_victim = &stats_for_unit(
                                of != nullptr ? of->unit_of(event.target_node) : std::string());
                            struck = character_ref(event.target_node, of);
                        }
                        std::optional<tl::core::UnitStats> wpb_victim_copy;
                        const tl::core::UnitStats& victim =
                            tl::core::wpb_r6_hold(wpb_strike, *wpb_victim, wpb_victim_copy);
#else
                        tl::core::UnitStats victim = player_stats;
                        CharacterRef struck;
                        if (event.target_node != 0) {
                            tl::core::LevelScript* of = event.target_machine != nullptr
                                                            ? event.target_machine
                                                            : script_owning(event.target_node);
                            victim = stats_for_unit(of != nullptr ? of->unit_of(event.target_node)
                                                                  : std::string());
                            struck = character_ref(event.target_node, of);
                        }
""" + E)

edit(RP, """                    std::string unit;
                    for (const auto& entry : scene_units) {
                        if (entry.second.node == event.target_node) unit = entry.first;
                    }
                    for (const auto& owner_entry : spawned) {
                        for (const SpawnedUnit& made : owner_entry.second) {
                            if (made.id == event.target_node) unit = made.unit;
                        }
                    }
                    strike_glancing(event);
""", A + """                    // r6lookups: the same name, without the walk of every placed unit.
                    std::string unit = wpb_r6_struck_unit(*this, event.target_node);
#else
                    std::string unit;
                    for (const auto& entry : scene_units) {
                        if (entry.second.node == event.target_node) unit = entry.first;
                    }
                    for (const auto& owner_entry : spawned) {
                        for (const SpawnedUnit& made : owner_entry.second) {
                            if (made.id == event.target_node) unit = made.unit;
                        }
                    }
""" + E + """                    strike_glancing(event);
""")

# --- renderer_combat.cpp: die_burst_or_flight, r6strike -----------------------------------------
edit(RC, """#include "render/renderer_impl.h"

namespace tl::render {
""", """#include "render/renderer_impl.h"
#if defined(TL_PLATFORM_ARKOS)
#include "core/wpb_r6_switch.h"

#include <optional>
#endif

namespace tl::render {
""")

edit(RC, """    const tl::core::UnitStats victim = stats_for_unit(event.unit);
    Ogre::Vector3 feet = Ogre::Vector3::ZERO;
    if (!unit_node_position(event.node_id, feet)) return false;
""", A + """    // PORT (ArkOS speed, wpb r6strike): the book's stats held, not copied.
    std::optional<tl::core::UnitStats> wpb_copy;
    const tl::core::UnitStats& victim =
        tl::core::wpb_r6_hold(tl::core::wpb_r6_strike(), stats_for_unit(event.unit), wpb_copy);
#else
    const tl::core::UnitStats victim = stats_for_unit(event.unit);
#endif
    Ogre::Vector3 feet = Ogre::Vector3::ZERO;
    if (!unit_node_position(event.node_id, feet)) return false;
""")

# --- world_combat.cpp: hurt_unit, unit_use_target, drop_death_loot_at, r6strike ------------------
edit(WC, """#include "core/world.h"
#include "formats/unit_data.h"
""", """#include "core/world.h"
#include "formats/unit_data.h"
#if defined(TL_PLATFORM_ARKOS)
#include "core/wpb_r6_switch.h"

#include <optional>
#endif
""")

edit(WC, """    const tl::core::UnitStats target_stats = stats_for_unit(unit);
    const std::string display =
        target_stats.display_name.empty() ? unit : target_stats.display_name;
""", A + """    // PORT (ArkOS speed, wpb r6strike): the book's stats held, not copied (read only before
    // anything below can run a nested event; the book changes only at a level's load).
    std::optional<tl::core::UnitStats> wpb_copy;
    const tl::core::UnitStats& target_stats =
        tl::core::wpb_r6_hold(tl::core::wpb_r6_strike(), stats_for_unit(unit), wpb_copy);
#else
    const tl::core::UnitStats target_stats = stats_for_unit(unit);
#endif
    const std::string display =
        target_stats.display_name.empty() ? unit : target_stats.display_name;
""")

edit(WC, """    const std::string unit = machine->unit_of(node);
    const tl::core::UnitStats stats = stats_for_unit(unit);
    machine->unit_health(node, target.hp, target.max_hp);
""", """    const std::string unit = machine->unit_of(node);
""" + A + """    // PORT (ArkOS speed, wpb r6strike): the book's stats held, not copied.
    std::optional<tl::core::UnitStats> wpb_copy;
    const tl::core::UnitStats& stats =
        tl::core::wpb_r6_hold(tl::core::wpb_r6_strike(), stats_for_unit(unit), wpb_copy);
#else
    const tl::core::UnitStats stats = stats_for_unit(unit);
#endif
    machine->unit_health(node, target.hp, target.max_hp);
""")

edit(WC, """                               int64_t attacker) {
    const tl::core::UnitStats stats = stats_for_unit(unit);
    if (!loot_tables_built) {
""", """                               int64_t attacker) {
""" + A + """    // PORT (ArkOS speed, wpb r6strike): the book's stats held, not copied.
    std::optional<tl::core::UnitStats> wpb_copy;
    const tl::core::UnitStats& stats =
        tl::core::wpb_r6_hold(tl::core::wpb_r6_strike(), stats_for_unit(unit), wpb_copy);
#else
    const tl::core::UnitStats stats = stats_for_unit(unit);
#endif
    if (!loot_tables_built) {
""")

# --- world_effects.cpp: unit_node_position (r6lookups), show_player_blow (r6strike) -------------
edit(WE, """#if defined(TL_PLATFORM_ARKOS)
#include "core/wpa_switch.h"
#endif
""", """#if defined(TL_PLATFORM_ARKOS)
#include "core/wpa_switch.h"
#include "core/wpb_r6_switch.h"

#include <cstdio>
#include <optional>
#endif
""")

edit(WE, """bool World::unit_node_position(int64_t node, ogre::Vector3& at) {
    if (node == 0) {
        if (subject_node == nullptr) return false;
        at = view_position(subject_node);
        return true;
    }
    for (const auto& entry : scene_units) {
        if (entry.second.node != node || entry.second.entity == nullptr) continue;
        const Ogre::SceneNode* sn = view_parent_node(entry.second.entity);
        if (sn == nullptr) continue;
        at = view_derived_position(sn);
        return true;
    }
""", """bool World::unit_node_position(int64_t node, ogre::Vector3& at) {
    if (node == 0) {
        if (subject_node == nullptr) return false;
        at = view_position(subject_node);
        return true;
    }
""" + A + """    // PORT (ArkOS speed, wpb r6lookups): the placed units on the node from the port's index
    // (each node's entries in the multimap's order, so the first that answers is today's).
    if (tl::core::wpb_r6_lookups() && tl::core::wpb_r6_units_by_node_ready(*this)) {
        const Ogre::SceneNode* found = nullptr;
        const auto listed = scene_units_by_node.find(node);
        if (listed != scene_units_by_node.end()) {
            for (const SceneUnit* unit : listed->second) {
                if (unit->node != node || unit->entity == nullptr) continue;
                const Ogre::SceneNode* sn = view_parent_node(unit->entity);
                if (sn == nullptr) continue;
                found = sn;
                break;
            }
        }
        if (tl::core::wpb_r6_check()) {
            const Ogre::SceneNode* old = nullptr;
            for (const auto& entry : scene_units) {
                if (entry.second.node != node || entry.second.entity == nullptr) continue;
                const Ogre::SceneNode* sn = view_parent_node(entry.second.entity);
                if (sn == nullptr) continue;
                old = sn;
                break;
            }
            if (old != found) {
                ++tl::core::wpb_r6_mismatches();
                std::fprintf(stderr, "wpb r6 check: unit_node_position(%lld) node %p, today %p\\n",
                             static_cast<long long>(node), static_cast<const void*>(found),
                             static_cast<const void*>(old));
            }
        }
        if (found != nullptr) {
            at = view_derived_position(found);
            return true;
        }
    } else {
        for (const auto& entry : scene_units) {
            if (entry.second.node != node || entry.second.entity == nullptr) continue;
            const Ogre::SceneNode* sn = view_parent_node(entry.second.entity);
            if (sn == nullptr) continue;
            at = view_derived_position(sn);
            return true;
        }
    }
#else
    for (const auto& entry : scene_units) {
        if (entry.second.node != node || entry.second.entity == nullptr) continue;
        const Ogre::SceneNode* sn = view_parent_node(entry.second.entity);
        if (sn == nullptr) continue;
        at = view_derived_position(sn);
        return true;
    }
""" + E)

edit(WE, """    const ogre::Vector3 from = view_position(subject_node);
    const tl::core::UnitStats victim = stats_for_unit(unit);
    if (last_blow_blocked) add_combat_text(tl::core::CombatText::Blocked, at);
""", """    const ogre::Vector3 from = view_position(subject_node);
""" + A + """    // PORT (ArkOS speed, wpb r6strike): the book's stats held, not copied.
    std::optional<tl::core::UnitStats> wpb_copy;
    const tl::core::UnitStats& victim =
        tl::core::wpb_r6_hold(tl::core::wpb_r6_strike(), stats_for_unit(unit), wpb_copy);
#else
    const tl::core::UnitStats victim = stats_for_unit(unit);
#endif
    if (last_blow_blocked) add_combat_text(tl::core::CombatText::Blocked, at);
""")
