"""wpd round 6 (RG353V): fight / effects / casts per-unit overhead, and the quiet log for honest
measurements. Switch: core/wpd_r6_switch.h (TL_WPD_OFF '1'/'all'/'r6' or the tags r6tick,
r6casts, r6swings; TL_WPD_CHECK=1; TL_WPD_PROF=1).

quiet log: TL_LOG_QUIET=1 (read once; default off = today's log) drops Debug/Info lines before
           any formatting unless the format/message starts with two spaces (the periodic
           reports) or contains 'check' or 'r6'. Warnings and errors always pass.
r6tick:    World::update_unit_effects: a unit whose effect manager is empty (no effect on any of
           the three lists, no affix, all-zero totals bit for bit, no theme) runs only what still
           acts on an empty manager, in the same order: knock_back_unit with the zero push,
           convert_held_statuses (its state-gated DEBUG line), set_unit_stunned(false), the
           STUNNED theme removal (the theme pointer resolved once per frame, which is what the
           name test resolves to), the events, update_unit_hp_of. update_effects, the effect
           particles, the per-type walks, update_affixes, calculate_effect_values and
           delete_dead_effects have nothing to act on and are skipped.
r6casts:   update_worn_skill_managers compares each slot's item name in place (no copy).
PROF:      TL_WPD_PROF=1, one line every 150 frames from draw_weapon_trails.
Applied after the shared mods; every anchor matches once in that tree.
"""
from _modlib import edit

LOG = "src/core/log.cpp"
EM_H = "src/core/effect_manager.h"
WUE = "src/core/world_unit_effects.cpp"
ITEMS = "src/render/renderer_items.cpp"
SK = "src/render/renderer_unit_skills.cpp"
PROCS = "src/core/world_procs.cpp"
TRAIL = "src/render/renderer_weapon_trail.cpp"

# ================================================================ quiet log: log.cpp
edit(LOG,
     "#include <string>\n",
     "#include <string>\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "#include <cstdlib>\n"
     "#include <cstring>\n"
     "#endif\n")

edit(LOG,
     "bool g_open = false;\n",
     "bool g_open = false;\n"
     "\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "// Torchlight (RG353V, wpd r6): TL_LOG_QUIET=1 (read once) drops Debug and Info lines before\n"
     "// they are formatted, so a measurement with the log on pays what a player's build pays (logs\n"
     "// off: nothing formatted). Kept: a line whose text starts with two spaces (the periodic\n"
     "// reports: '  sections', '  per character', '  wpX r6: ...'), or that holds 'check' or 'r6';\n"
     "// every warning and error.\n"
     "bool quiet_drops(LogLevel level, const char* text) {\n"
     "    static const bool quiet = [] {\n"
     "        const char* v = std::getenv(\"TL_LOG_QUIET\");\n"
     "        return v != nullptr && *v != '\\0' && std::strcmp(v, \"0\") != 0;\n"
     "    }();\n"
     "    if (!quiet || text == nullptr) return false;\n"
     "    if (level != LogLevel::Debug && level != LogLevel::Info) return false;\n"
     "    if (text[0] == ' ' && text[1] == ' ') return false;\n"
     "    return std::strstr(text, \"check\") == nullptr && std::strstr(text, \"r6\") == nullptr;\n"
     "}\n"
     "#endif\n")

edit(LOG,
     "void log_write(LogLevel level, const char* file, int line, const std::string& message) {\n"
     "    if (level < g_min_level) return;\n",
     "void log_write(LogLevel level, const char* file, int line, const std::string& message) {\n"
     "    if (level < g_min_level) return;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (quiet_drops(level, message.c_str())) return;\n"
     "#endif\n")

edit(LOG,
     "    if (level < g_min_level) return;  // before the formatting, not after it\n",
     "    if (level < g_min_level) return;  // before the formatting, not after it\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // wpd r6 TL_LOG_QUIET, before the formatting too; a line logged as (\"%s\", text) is judged by its text\n"
     "    // (the section and PROF reports are logged that way and must stay).\n"
     "    if (fmt != nullptr && std::strcmp(fmt, \"%s\") == 0) {\n"
     "        va_list peek;\n"
     "        va_start(peek, fmt);\n"
     "        const char* text = va_arg(peek, const char*);\n"
     "        va_end(peek);\n"
     "        if (quiet_drops(level, text)) return;\n"
     "    } else if (quiet_drops(level, fmt)) {\n"
     "        return;\n"
     "    }\n"
     "#endif\n")

# ================================================================ r6tick: effect_manager.h
edit(EM_H,
     "#include <array>\n",
     "#include <array>\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "#include <cstring>\n"
     "#endif\n")

edit(EM_H,
     "    const std::vector<LiveAffix>& affixes() const { return affixes_; }\n",
     "    const std::vector<LiveAffix>& affixes() const { return affixes_; }\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    /// Torchlight (RG353V, wpd r6tick): nothing for a unit's per-frame tick to act on - no\n"
     "    /// effect on any of the three lists, no affix, every per-type total +0.0 (bit for bit,\n"
     "    /// what calculate_effect_values() leaves for empty lists) and no theme. Then\n"
     "    /// update_effects, take_effect_fx, the per-type walks, update_affixes,\n"
     "    /// calculate_effect_values and delete_dead_effects change nothing.\n"
     "    bool wpd_idle() const {\n"
     "        if (!lists_[0].empty() || !lists_[1].empty() || !lists_[2].empty()) return false;\n"
     "        if (!affixes_.empty() || !themes_.empty()) return false;\n"
     "        static const std::array<float, kEffectTypeCacheCount> zero{};\n"
     "        return std::memcmp(cache_.data(), zero.data(), sizeof(float) * cache_.size()) == 0;\n"
     "    }\n"
     "#endif\n")

# ================================================================ r6tick: world_unit_effects.cpp
edit(WUE,
     '#include "core/wpa_r4_switch.h"\n',
     '#include "core/wpa_r4_switch.h"\n'
     '#include "core/wpd_r6_switch.h"\n')

OLD_TICK = (
    "void World::update_unit_effects(float dt) {\n"
    "    if (!(dt > 0.0f)) return;\n"
    "    load_recharge_rates();\n"
    "    for (const MachineView& view : machines()) {\n"
    "        tl::core::LevelScript* machine = view.script;\n"
    "        for (int64_t node : machine->units_with_effects()) {\n"
    "            tl::core::EffectManager* effects = machine->unit_effects(node);\n"
    "            if (effects == nullptr || machine->unit_is_dead(node)) continue;\n"
    "            // In town (0x2a) `CCharacter::update`\n"
    "            // runs nothing but the town\n"
    "            // clock.\n"
    "            if (machine->unit_ai_state(node) == tl::core::ai_state::kInTown) continue;\n"
    "            update_unit_effects_of(view, node, dt);\n"
    "        }\n"
    "    }\n"
    "}\n"
    "\n"
    "// `CCharacter::update`: `updateEffects`, the manager's\n"
    "// `calculateEffectValues` and `deleteDeadEffects`, then `updateHP`.\n"
    "void World::update_unit_effects_of(const MachineView& view, int64_t node, float dt) {\n"
    "    tl::core::LevelScript* machine = view.script;\n"
    "    tl::core::EffectManager* effects = machine->unit_effects(node);\n"
    "    if (effects == nullptr) return;\n"
    "    load_recharge_rates();\n"
    "    const std::string unit = machine->unit_of(node);\n"
    "    std::vector<tl::core::ScriptEvent> events;\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    // wpa r4 'effects': the manager and name just looked up, handed on (nothing between).\n"
    "    const bool expired_summon = tl::core::wpa_r4_effects()\n"
    "                                    ? unit_update_effects_r4(machine, node, dt, events, effects, unit)\n"
    "                                    : unit_update_effects(machine, node, dt, events);\n"
    "#else\n"
    "    const bool expired_summon = unit_update_effects(machine, node, dt, events);\n"
    "#endif\n"
    "    effects->update_affixes(dt);\n"
    "    effects->calculate_effect_values();\n"
    "    effects->delete_dead_effects();\n"
    "    if (NodeMap* nodes = view.nodes; nodes != nullptr && !events.empty()) {\n"
    "        apply_script_events(events, *nodes);\n"
    "    }\n"
    "    // `SUMMON DURATION` run out: `die` (vtable +0x330).\n"
    "    if (expired_summon) {\n"
    "        TL_LOG_INFO(\"effects: %s's summon duration is over\", unit.c_str());\n"
    "        kill_unit(node, unit, /*fall=*/true, tl::core::LevelScript::kNoAttacker);\n"
    "        return;\n"
    "    }\n"
    "    update_unit_hp_of(view, node, effects, unit, dt, events);\n"
    "}\n")

NEW_TICK_ARKOS = (
    "// Torchlight (RG353V, wpd r6tick): the walk as upstream; a unit whose manager is empty\n"
    "// (EffectManager::wpd_idle) runs only the calls that still act on an empty manager, in\n"
    "// update_unit_effects_of's order:\n"
    "//   unit_update_effects(_r4): update_effects ages nothing; take_effect_fx gives no name (so\n"
    "//     unit_position/unit_radius, pure reads, are not needed); no SUMMON DURATION or STUN is\n"
    "//     held, so expired_summon and stunned are false; knock_back_push walks no effect and\n"
    "//     gives the zero vector, which knock_back_unit still sets; convert_held_statuses walks\n"
    "//     empty lists (kept: its DEBUG line for a unit in a no-convert state);\n"
    "//     set_unit_stunned(false) (kept: it sets the velocity scale and lets a unit in 0x28 go);\n"
    "//     the STUNNED theme taken off a drawn unit that has it (kept; the name test is\n"
    "//     has_unit_theme(book->get_unit_theme(name)), resolved once per frame after\n"
    "//     load_unit_themes(), the book's only writer, which loads once).\n"
    "//   update_affixes, calculate_effect_values (empty lists give the +0.0 totals and no theme\n"
    "//   already held) and delete_dead_effects: nothing to act on.\n"
    "//   The events, then update_unit_hp_of, unchanged.\n"
    "void World::update_unit_effects(float dt) {\n"
    "    if (!(dt > 0.0f)) return;\n"
    "    load_recharge_rates();\n"
    "    static const bool wpd_tick = tl::core::wpd_r6_tick();\n"
    "    static const bool wpd_check = tl::core::wpd_r6_check();\n"
    "    static const bool wpd_prof = tl::core::wpd_r6_prof();\n"
    "    tl::core::WpdR6Prof& prof = tl::core::wpd_r6_prof_data();\n"
    "    const uint64_t wpd_start = wpd_prof ? tl::core::wpd_r6_now_ns() : 0;\n"
    "    const tl::core::UnitTheme* stun_theme = nullptr;\n"
    "    bool stun_known = false;\n"
    "    for (const MachineView& view : machines()) {\n"
    "        tl::core::LevelScript* machine = view.script;\n"
    "        for (int64_t node : machine->units_with_effects()) {\n"
    "            tl::core::EffectManager* effects = machine->unit_effects(node);\n"
    "            if (effects == nullptr || machine->unit_is_dead(node)) continue;\n"
    "            // In town (0x2a) `CCharacter::update`\n"
    "            // runs nothing but the town\n"
    "            // clock.\n"
    "            if (machine->unit_ai_state(node) == tl::core::ai_state::kInTown) continue;\n"
    "            if (wpd_prof) ++prof.tick_units;\n"
    "            if (!wpd_tick || !effects->wpd_idle()) {\n"
    "                update_unit_effects_of(view, node, dt);\n"
    "                continue;\n"
    "            }\n"
    "            if (wpd_prof) ++prof.tick_idle;\n"
    "            if (wpd_check) {\n"
    "                // The full update for real; an idle manager must still be idle after it\n"
    "                // (unless the events or a death in update_unit_hp_of gave it something).\n"
    "                update_unit_effects_of(view, node, dt);\n"
    "                static unsigned reported = 0;\n"
    "                if (!machine->unit_is_dead(node) && machine->unit_effects(node) == effects &&\n"
    "                    !effects->wpd_idle() && tl::core::wpd_r6_report(reported)) {\n"
    "                    TL_LOG_WARN(\"wpd r6tick check: %s was idle and holds %zu effect(s), %zu \"\n"
    "                                \"affix(es), %zu theme(s) after the full update\",\n"
    "                                machine->unit_of(node).c_str(), effects->all_effects().size(),\n"
    "                                effects->affixes().size(), effects->themes().size());\n"
    "                }\n"
    "                continue;\n"
    "            }\n"
    "            const uint64_t wpd_t = wpd_prof ? tl::core::wpd_r6_now_ns() : 0;\n"
    "            load_recharge_rates();\n"
    "            const std::string unit = machine->unit_of(node);\n"
    "            std::vector<tl::core::ScriptEvent> events;\n"
    "            machine->knock_back_unit(node, tl::core::Vec3{});\n"
    "            convert_held_statuses(machine->unit_ai(node), effects, unit);\n"
    "            (void)machine->set_unit_stunned(node, false, quest_log.state(), events);\n"
    "            if (SceneUnit* drawn = scene_unit_of(machine, node)) {\n"
    "                load_unit_themes();\n"
    "                if (!stun_known) {\n"
    "                    stun_theme = unit_themes.get_unit_theme(\"STUNNED\");\n"
    "                    stun_known = true;\n"
    "                }\n"
    "                if (drawn->themes.themes.has_unit_theme(stun_theme)) {\n"
    "                    drawn->themes.themes.remove_unit_theme(stun_theme);\n"
    "                }\n"
    "            }\n"
    "            if (NodeMap* nodes = view.nodes; nodes != nullptr && !events.empty()) {\n"
    "                apply_script_events(events, *nodes);\n"
    "            }\n"
    "            update_unit_hp_of(view, node, effects, unit, dt, events);\n"
    "            if (wpd_prof) prof.tick_idle_ns += tl::core::wpd_r6_now_ns() - wpd_t;\n"
    "        }\n"
    "    }\n"
    "    if (wpd_prof) prof.tick_ns += tl::core::wpd_r6_now_ns() - wpd_start;\n"
    "}\n"
    "\n"
    "// `CCharacter::update`: `updateEffects`, the manager's\n"
    "// `calculateEffectValues` and `deleteDeadEffects`, then `updateHP`.\n"
    "// wpd r6 TL_WPD_PROF: the parts timed (no clock read when it is off).\n"
    "void World::update_unit_effects_of(const MachineView& view, int64_t node, float dt) {\n"
    "    tl::core::LevelScript* machine = view.script;\n"
    "    tl::core::EffectManager* effects = machine->unit_effects(node);\n"
    "    if (effects == nullptr) return;\n"
    "    load_recharge_rates();\n"
    "    const std::string unit = machine->unit_of(node);\n"
    "    std::vector<tl::core::ScriptEvent> events;\n"
    "    static const bool wpd_prof = tl::core::wpd_r6_prof();\n"
    "    tl::core::WpdR6Prof& prof = tl::core::wpd_r6_prof_data();\n"
    "    uint64_t wpd_t = wpd_prof ? tl::core::wpd_r6_now_ns() : 0;\n"
    "    const auto lap = [&wpd_t](uint64_t& slot) {\n"
    "        if (!wpd_prof) return;\n"
    "        const uint64_t now = tl::core::wpd_r6_now_ns();\n"
    "        slot += now - wpd_t;\n"
    "        wpd_t = now;\n"
    "    };\n"
    "    // wpa r4 'effects': the manager and name just looked up, handed on (nothing between).\n"
    "    const bool expired_summon = tl::core::wpa_r4_effects()\n"
    "                                    ? unit_update_effects_r4(machine, node, dt, events, effects, unit)\n"
    "                                    : unit_update_effects(machine, node, dt, events);\n"
    "    lap(prof.tick_ue_ns);\n"
    "    effects->update_affixes(dt);\n"
    "    lap(prof.tick_affix_ns);\n"
    "    effects->calculate_effect_values();\n"
    "    lap(prof.tick_calc_ns);\n"
    "    effects->delete_dead_effects();\n"
    "    lap(prof.tick_delete_ns);\n"
    "    if (NodeMap* nodes = view.nodes; nodes != nullptr && !events.empty()) {\n"
    "        apply_script_events(events, *nodes);\n"
    "    }\n"
    "    lap(prof.tick_events_ns);\n"
    "    // `SUMMON DURATION` run out: `die` (vtable +0x330).\n"
    "    if (expired_summon) {\n"
    "        TL_LOG_INFO(\"effects: %s's summon duration is over\", unit.c_str());\n"
    "        kill_unit(node, unit, /*fall=*/true, tl::core::LevelScript::kNoAttacker);\n"
    "        return;\n"
    "    }\n"
    "    update_unit_hp_of(view, node, effects, unit, dt, events);\n"
    "    lap(prof.tick_hp_ns);\n"
    "}\n")

# The upstream text with its own inner #if, kept verbatim in the #else branch.
edit(WUE, OLD_TICK,
     "#if defined(TL_PLATFORM_ARKOS)\n" + NEW_TICK_ARKOS + "#else\n" + OLD_TICK + "#endif\n")

# ================================================================ PROF: renderer_items.cpp (swings)
edit(ITEMS,
     '#include "core/wpd_r5_switch.h"\n',
     '#include "core/wpd_r5_switch.h"\n'
     '#include "core/wpd_r6_switch.h"\n')

edit(ITEMS,
     "    std::vector<tl::core::ScriptEvent> events;\n"
     "    for (auto& entry : scene_units) {\n"
     "        SceneUnit& unit = entry.second;\n"
     "        if (unit.playing_state == nullptr || !unit.playing_state->getEnabled()) continue;\n"
     "        if (unit.node == 0 || script.unit_is_dead(unit.node)) continue;\n",
     "    std::vector<tl::core::ScriptEvent> events;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // wpd r6 TL_WPD_PROF: counts and ns (no clock read when it is off).\n"
     "    static const bool wpd_prof = tl::core::wpd_r6_prof();\n"
     "    tl::core::WpdR6Prof& wpd = tl::core::wpd_r6_prof_data();\n"
     "    const uint64_t wpd_start = wpd_prof ? tl::core::wpd_r6_now_ns() : 0;\n"
     "#endif\n"
     "    for (auto& entry : scene_units) {\n"
     "        SceneUnit& unit = entry.second;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        if (wpd_prof) ++wpd.swing_walked;\n"
     "#endif\n"
     "        if (unit.playing_state == nullptr || !unit.playing_state->getEnabled()) continue;\n"
     "        if (unit.node == 0 || script.unit_is_dead(unit.node)) continue;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        if (wpd_prof) ++wpd.swing_passed;\n"
     "#endif\n")

edit(ITEMS,
     "        if (tl::core::LevelScript* owner = script_owning(unit.node)) {\n"
     "            owner->attack_hit(unit.node, quest_log.state(), events);\n"
     "            if (owner == &script) {\n",
     "        if (tl::core::LevelScript* owner = script_owning(unit.node)) {\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "            const uint64_t wpd_h0 = wpd_prof ? tl::core::wpd_r6_now_ns() : 0;\n"
     "#endif\n"
     "            owner->attack_hit(unit.node, quest_log.state(), events);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "            const uint64_t wpd_h1 = wpd_prof ? tl::core::wpd_r6_now_ns() : 0;\n"
     "            if (wpd_prof) {\n"
     "                ++wpd.swing_hits;\n"
     "                wpd.swing_hit_ns += wpd_h1 - wpd_h0;\n"
     "            }\n"
     "#endif\n"
     "            if (owner == &script) {\n")

edit(ITEMS,
     "                    if (&machine.script != owner || events.empty()) continue;\n"
     "                    apply_script_events(events, machine.nodes);\n"
     "                }\n"
     "            }\n"
     "            events.clear();\n"
     "        }\n"
     "    }\n"
     "}\n",
     "                    if (&machine.script != owner || events.empty()) continue;\n"
     "                    apply_script_events(events, machine.nodes);\n"
     "                }\n"
     "            }\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "            if (wpd_prof) wpd.swing_events_ns += tl::core::wpd_r6_now_ns() - wpd_h1;\n"
     "#endif\n"
     "            events.clear();\n"
     "        }\n"
     "    }\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (wpd_prof) wpd.swing_ns += tl::core::wpd_r6_now_ns() - wpd_start;\n"
     "#endif\n"
     "}\n")

# ================================================================ PROF: renderer_unit_skills.cpp
edit(SK,
     '#include "core/wpd_r5_switch.h"\n',
     '#include "core/wpd_r5_switch.h"\n'
     '#include "core/wpd_r6_switch.h"\n')

edit(SK,
     "void Renderer::Impl::step_unit_skills(float delta) {\n"
     "    if (!(delta > 0.0f)) return;\n",
     "void Renderer::Impl::step_unit_skills(float delta) {\n"
     "    if (!(delta > 0.0f)) return;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // wpd r6 TL_WPD_PROF: counts and ns (no clock read when it is off).\n"
     "    static const bool wpd_prof = tl::core::wpd_r6_prof();\n"
     "    tl::core::WpdR6Prof& wpd = tl::core::wpd_r6_prof_data();\n"
     "    const uint64_t wpd_start = wpd_prof ? tl::core::wpd_r6_now_ns() : 0;\n"
     "#endif\n")

edit(SK,
     "        UnitSkillPlayback& p = unit_skill_playbacks[i];\n"
     "        tl::core::LevelScript::UnitCasting* k = p.machine->unit_casting(p.node);\n",
     "        UnitSkillPlayback& p = unit_skill_playbacks[i];\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        if (wpd_prof) ++wpd.cast_playbacks;\n"
     "#endif\n"
     "        tl::core::LevelScript::UnitCasting* k = p.machine->unit_casting(p.node);\n")

edit(SK,
     "        if (state != nullptr && !keys.empty()) {\n"
     "            const std::vector<int> groups =\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        if (wpd_prof) wpd.cast_keys += keys.size();\n"
     "#endif\n"
     "        if (state != nullptr && !keys.empty()) {\n"
     "            const std::vector<int> groups =\n")

edit(SK,
     "                unit_event_caster = unit_event_caster_for(owner, node);\n"
     "                const int applied = k->runner.trigger_event(\n"
     "                    group, context, [this, owner, node](const std::string& n) {\n"
     "                        return unit_skill_named(*owner, node, n);\n"
     "                    });\n",
     "                unit_event_caster = unit_event_caster_for(owner, node);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "                const uint64_t wpd_g0 = wpd_prof ? tl::core::wpd_r6_now_ns() : 0;\n"
     "#endif\n"
     "                const int applied = k->runner.trigger_event(\n"
     "                    group, context, [this, owner, node](const std::string& n) {\n"
     "                        return unit_skill_named(*owner, node, n);\n"
     "                    });\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "                if (wpd_prof) {\n"
     "                    ++wpd.cast_groups;\n"
     "                    wpd.cast_trigger_ns += tl::core::wpd_r6_now_ns() - wpd_g0;\n"
     "                }\n"
     "#endif\n")

edit(SK,
     "    // Every unit holding a skill.\n"
     "    for (const MachineView& view : machines()) {\n"
     "        tl::core::LevelScript* const owner = view.script;\n"
     "        for (int64_t node : owner->casting_units()) step_unit_skill_manager(*owner, node, delta);\n"
     "    }\n"
     "}\n",
     "    // Every unit holding a skill.\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    const uint64_t wpd_m0 = wpd_prof ? tl::core::wpd_r6_now_ns() : 0;\n"
     "#endif\n"
     "    for (const MachineView& view : machines()) {\n"
     "        tl::core::LevelScript* const owner = view.script;\n"
     "        for (int64_t node : owner->casting_units()) step_unit_skill_manager(*owner, node, delta);\n"
     "    }\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (wpd_prof) {\n"
     "        const uint64_t wpd_end = tl::core::wpd_r6_now_ns();\n"
     "        wpd.cast_mgr_ns += wpd_end - wpd_m0;\n"
     "        wpd.cast_ns += wpd_end - wpd_start;\n"
     "    }\n"
     "#endif\n"
     "}\n")

# ================================================================ r6casts + PROF: world_procs.cpp
edit(PROCS,
     '#include "core/world.h"\n',
     '#include "core/world.h"\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '#include "core/wpd_r6_switch.h"\n'
     '#endif\n')

edit(PROCS,
     "    for (size_t location = 0; location < worn_skill_runners.size(); ++location) {\n"
     "        const bool worn = location < slots.size() && slots[location].count > 0;\n"
     "        const std::string item = worn ? slots[location].item.name : std::string();\n"
     "        if (item != worn_skill_runner_items[location]) {\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // wpd r6casts: the slot's name compared where it is (the runner list and its names are\n"
     "    // not the slot's, so the reference stays valid across the clear and the assignment).\n"
     "    static const bool wpd_casts = tl::core::wpd_r6_casts();\n"
     "    static const bool wpd_prof = tl::core::wpd_r6_prof();\n"
     "    static const std::string wpd_no_item;\n"
     "    const uint64_t wpd_start = wpd_prof ? tl::core::wpd_r6_now_ns() : 0;\n"
     "#endif\n"
     "    for (size_t location = 0; location < worn_skill_runners.size(); ++location) {\n"
     "        const bool worn = location < slots.size() && slots[location].count > 0;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        const std::string wpd_copy =\n"
     "            wpd_casts ? std::string() : (worn ? slots[location].item.name : std::string());\n"
     "        const std::string& item =\n"
     "            wpd_casts ? (worn ? slots[location].item.name : wpd_no_item) : wpd_copy;\n"
     "#else\n"
     "        const std::string item = worn ? slots[location].item.name : std::string();\n"
     "#endif\n"
     "        if (item != worn_skill_runner_items[location]) {\n")

edit(PROCS,
     "        worn_skill_runners[location].update(delta, player_cast_context(), lookup);\n"
     "    }\n"
     "}\n",
     "        worn_skill_runners[location].update(delta, player_cast_context(), lookup);\n"
     "    }\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (wpd_prof) tl::core::wpd_r6_prof_data().worn_ns += tl::core::wpd_r6_now_ns() - wpd_start;\n"
     "#endif\n"
     "}\n")

# ================================================================ PROF report: renderer_weapon_trail.cpp
edit(TRAIL,
     '#include "render/renderer_impl.h"\n',
     '#include "render/renderer_impl.h"\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '#include "core/log.h"\n'
     '#include "core/wpd_r6_switch.h"\n'
     '#endif\n')

edit(TRAIL,
     "void Renderer::Impl::draw_weapon_trails() {\n"
     "    draw_character_trails(player_trails);\n"
     "    for (auto& entry : unit_trails) draw_character_trails(entry.second);\n"
     "}\n",
     "void Renderer::Impl::draw_weapon_trails() {\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // wpd r6 TL_WPD_PROF: this step timed, and every 150 frames (this runs once per\n"
     "    // unpaused frame, last of the effects and casts) the round's counters reported per frame.\n"
     "    static const bool wpd_prof = tl::core::wpd_r6_prof();\n"
     "    const uint64_t wpd_start = wpd_prof ? tl::core::wpd_r6_now_ns() : 0;\n"
     "#endif\n"
     "    draw_character_trails(player_trails);\n"
     "    for (auto& entry : unit_trails) draw_character_trails(entry.second);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (!wpd_prof) return;\n"
     "    tl::core::WpdR6Prof& w = tl::core::wpd_r6_prof_data();\n"
     "    w.trails_ns += tl::core::wpd_r6_now_ns() - wpd_start;\n"
     "    if (++w.frames < 150) return;\n"
     "    const double f = static_cast<double>(w.frames);\n"
     "    const auto ms = [f](uint64_t ns) { return static_cast<double>(ns) / 1.0e6 / f; };\n"
     "    const auto per = [f](uint64_t n) { return static_cast<double>(n) / f; };\n"
     "    TL_LOG_INFO(\"  wpd r6: swings %.3f ms (walked %.1f, passed %.1f, hits %.2f: attack_hit \"\n"
     "                \"%.3f, events %.3f) | tick %.3f ms (units %.1f, idle %.1f: %.3f; full: \"\n"
     "                \"updateEffects %.3f, affixes %.3f, calc %.3f, delete %.3f, events %.3f, hp \"\n"
     "                \"%.3f) | casts %.3f ms (playbacks %.1f, keys %.2f, groups %.2f: trigger %.3f; \"\n"
     "                \"managers %.3f) | worn %.3f | trails %.3f  (per frame, %llu frames)\",\n"
     "                ms(w.swing_ns), per(w.swing_walked), per(w.swing_passed), per(w.swing_hits),\n"
     "                ms(w.swing_hit_ns), ms(w.swing_events_ns), ms(w.tick_ns), per(w.tick_units),\n"
     "                per(w.tick_idle), ms(w.tick_idle_ns), ms(w.tick_ue_ns), ms(w.tick_affix_ns),\n"
     "                ms(w.tick_calc_ns), ms(w.tick_delete_ns), ms(w.tick_events_ns),\n"
     "                ms(w.tick_hp_ns), ms(w.cast_ns), per(w.cast_playbacks), per(w.cast_keys),\n"
     "                per(w.cast_groups), ms(w.cast_trigger_ns), ms(w.cast_mgr_ns), ms(w.worn_ns),\n"
     "                ms(w.trails_ns), static_cast<unsigned long long>(w.frames));\n"
     "    w = tl::core::WpdR6Prof{};\n"
     "#endif\n"
     "}\n")
