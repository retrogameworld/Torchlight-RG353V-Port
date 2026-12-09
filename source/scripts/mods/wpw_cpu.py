"""wpd round 5 (RG353V): unit-update CPU leftovers with identical results, and the ground-label
throttle that follows the governor. Switch: core/wpd_r5_switch.h (TL_WPD_OFF, TL_WPD_CHECK).

r5effects: EffectManager::calculate_effect_values() returns at once when every input it reads
           (per held effect of the passive and dynamic lists, in order: type, expired(), the
           word-duration test, value, theme; and the effect type table) equals its last run's.
r5themes:  step_unit_themes' walk over the machines asks unit_ai_state() only where
           unit_visible() found the unit (they share their guard) and stops once dead and
           visible are both settled.
r5labels:  while the governor is engaged, step_ground_labels re-projects every 2nd frame (level
           3: every 3rd); any change of the item list, a target, the HUD, or the labels being
           shut forces the full frame.
Applied after the shared mods; every anchor matches once in that tree.
"""
from _modlib import edit

EM_H = "src/core/effect_manager.h"
EM = "src/core/effect_manager.cpp"
ITEMS = "src/render/renderer_items.cpp"
HUD_H = "src/render/game_hud.h"
HUD = "src/render/game_hud.cpp"

# ================================================================ r5effects: effect_manager.h
edit(EM_H,
     "    void calculate_effect_values();\n",
     "    void calculate_effect_values();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    /// Torchlight (RG353V, wpd r5effects): calculate_effect_values()' own body; the public\n"
     "    /// name returns early when its inputs are those of its last run (core/wpd_r5_switch.h).\n"
     "    void wpd_calculate_full();\n"
     "#endif\n")

edit(EM_H,
     "        cache_ = values;\n",
     "        cache_ = values;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        wpd_sig_valid_ = false;  // the cache no longer what the inputs give\n"
     "#endif\n")

edit(EM_H,
     "    std::vector<const UnitTheme*> themes_;\n",
     "    std::vector<const UnitTheme*> themes_;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    /// wpd r5effects: everything calculate_effect_values() reads of one held effect.\n"
     "    struct WpdEffectSig {\n"
     "        const UnitTheme* theme = nullptr;\n"
     "        float value = 0.0f;\n"
     "        int type = 0;\n"
     "        bool expired = false;\n"
     "        bool word = false;\n"
     "    };\n"
     "    /// The inputs of the run that left `cache_` and `themes_` as they are (valid only with\n"
     "    /// `wpd_sig_valid_`), the table it read, and the scratch the next run's go in. Copied\n"
     "    /// and moved with the manager, together with the results they describe.\n"
     "    std::vector<WpdEffectSig> wpd_sig_;\n"
     "    std::vector<WpdEffectSig> wpd_sig_next_;\n"
     "    const EffectTypeTable* wpd_sig_types_ = nullptr;\n"
     "    bool wpd_sig_valid_ = false;\n"
     "#endif\n")

# ================================================================ r5effects: effect_manager.cpp
edit(EM,
     '#include "core/unit_themes.h"\n',
     '#include "core/unit_themes.h"\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '#include "core/log.h"\n'
     '#include "core/wpd_r5_switch.h"\n'
     '\n'
     '#include <cstring>\n'
     '#endif\n')

edit(EM,
     "void EffectManager::calculate_effect_values() {\n"
     "    // `CEffectManager::calculateEffectValues()`:\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "// Torchlight (RG353V, wpd r5effects): `cache_` and `themes_` are a pure function of, per\n"
     "// effect of lists 0 and 1 in list order, its type, expired(), duration_is_word(duration),\n"
     "// value and theme, plus the effect type table (effect_is_per_tick). When all of these equal\n"
     "// the last run's, that run's results stand. Nothing else writes `cache_` or `themes_` except\n"
     "// set_cached_values(), which drops the memo. The table is compared by address: it is loaded\n"
     "// once and never edited after (TL_WPD_CHECK=1 would show it otherwise).\n"
     "void EffectManager::calculate_effect_values() {\n"
     "    static const bool on = wpd_r5_effects();\n"
     "    if (!on) {\n"
     "        wpd_calculate_full();\n"
     "        return;\n"
     "    }\n"
     "    std::vector<WpdEffectSig>& now = wpd_sig_next_;\n"
     "    now.clear();\n"
     "    for (int activation = 0; activation < 2; ++activation) {\n"
     "        for (const LiveEffect& live : lists_[static_cast<size_t>(activation)]) {\n"
     "            WpdEffectSig sig;\n"
     "            sig.theme = live.theme;\n"
     "            sig.value = live.value;\n"
     "            sig.type = live.effect.type;\n"
     "            sig.expired = live.expired();\n"
     "            sig.word = duration_is_word(live.effect.duration);\n"
     "            now.push_back(sig);\n"
     "        }\n"
     "    }\n"
     "    bool same = wpd_sig_valid_ && wpd_sig_types_ == context_.types && now.size() == wpd_sig_.size();\n"
     "    for (size_t i = 0; same && i < now.size(); ++i) {\n"
     "        const WpdEffectSig& a = now[i];\n"
     "        const WpdEffectSig& b = wpd_sig_[i];\n"
     "        // The value bit for bit: a NaN or a signed zero is no false match.\n"
     "        same = a.theme == b.theme && a.type == b.type && a.expired == b.expired &&\n"
     "               a.word == b.word && std::memcmp(&a.value, &b.value, sizeof(float)) == 0;\n"
     "    }\n"
     "    if (same) {\n"
     "        if (wpd_r5_check()) {\n"
     "            const std::array<float, kEffectTypeCacheCount> kept_cache = cache_;\n"
     "            const std::vector<const UnitTheme*> kept_themes = themes_;\n"
     "            wpd_calculate_full();\n"
     "            static unsigned reported = 0;\n"
     "            if ((std::memcmp(kept_cache.data(), cache_.data(), sizeof(float) * cache_.size()) != 0 ||\n"
     "                 kept_themes != themes_) &&\n"
     "                wpd_r5_report(reported)) {\n"
     "                size_t first = 0;\n"
     "                while (first < cache_.size() &&\n"
     "                       std::memcmp(&kept_cache[first], &cache_[first], sizeof(float)) == 0) {\n"
     "                    ++first;\n"
     "                }\n"
     "                TL_LOG_WARN(\"wpd r5effects check: memo differs (first type %zu: %f vs %f; themes %zu vs %zu)\",\n"
     "                            first, first < cache_.size() ? static_cast<double>(kept_cache[first]) : 0.0,\n"
     "                            first < cache_.size() ? static_cast<double>(cache_[first]) : 0.0,\n"
     "                            kept_themes.size(), themes_.size());\n"
     "            }\n"
     "        }\n"
     "        return;\n"
     "    }\n"
     "    wpd_calculate_full();\n"
     "    wpd_sig_.swap(now);\n"
     "    wpd_sig_types_ = context_.types;\n"
     "    wpd_sig_valid_ = true;\n"
     "}\n"
     "\n"
     "void EffectManager::wpd_calculate_full() {\n"
     "#else\n"
     "void EffectManager::calculate_effect_values() {\n"
     "#endif\n"
     "    // `CEffectManager::calculateEffectValues()`:\n")

# ================================================================ renderer_items.cpp
edit(ITEMS,
     '#include "core/wpb_r4_switch.h"\n',
     '#include "core/wpb_r4_switch.h"\n'
     '#include "core/wpd_r4_governor.h"\n'
     '#include "core/wpd_r5_switch.h"\n')

# ---- r5themes: the per-unit machine walk
THEMES_OLD = (
    "        for (const tl::core::LevelScript* machine : sources.machines) {\n"
    "            if (machine->unit_is_dead(su.node)) dead = true;\n"
    "            if (visible < 0) {\n"
    "                visible = machine->unit_visible(su.node);\n"
    "                ai_state = machine->unit_ai_state(su.node);\n"
    "            }\n"
    "        }\n"
    "        // A unit no machine runs (the menu's): its node's own flag.\n")
THEMES_NEW = (
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "        // Torchlight (RG353V, wpd r5themes): unit_visible() and unit_ai_state() share their\n"
    "        // guard (no record or no character: both -1), so ai_state is asked only where visible\n"
    "        // was found (elsewhere it would be -1, its value already); `dead` never goes back to\n"
    "        // false and `visible` is set once, so the walk stops when both are settled.\n"
    "        static const bool wpd_themes = tl::core::wpd_r5_themes();\n"
    "        if (wpd_themes) {\n"
    "            for (const tl::core::LevelScript* machine : sources.machines) {\n"
    "                if (!dead && machine->unit_is_dead(su.node)) dead = true;\n"
    "                if (visible < 0) {\n"
    "                    visible = machine->unit_visible(su.node);\n"
    "                    if (visible >= 0) ai_state = machine->unit_ai_state(su.node);\n"
    "                }\n"
    "                if (dead && visible >= 0) break;\n"
    "            }\n"
    "            if (tl::core::wpd_r5_check()) {\n"
    "                bool old_dead = false;\n"
    "                int32_t old_visible = -1;\n"
    "                int32_t old_ai = -1;\n"
    "                for (const tl::core::LevelScript* machine : sources.machines) {\n"
    "                    if (machine->unit_is_dead(su.node)) old_dead = true;\n"
    "                    if (old_visible < 0) {\n"
    "                        old_visible = machine->unit_visible(su.node);\n"
    "                        old_ai = machine->unit_ai_state(su.node);\n"
    "                    }\n"
    "                }\n"
    "                static unsigned reported = 0;\n"
    "                if ((old_dead != dead || old_visible != visible || old_ai != ai_state) &&\n"
    "                    tl::core::wpd_r5_report(reported)) {\n"
    "                    TL_LOG_WARN(\"wpd r5themes check: unit '%s' dead %d/%d visible %d/%d ai %d/%d\",\n"
    "                                entry.first.c_str(), old_dead ? 1 : 0, dead ? 1 : 0,\n"
    "                                static_cast<int>(old_visible), static_cast<int>(visible),\n"
    "                                static_cast<int>(old_ai), static_cast<int>(ai_state));\n"
    "                }\n"
    "            }\n"
    "        } else {\n"
    "            for (const tl::core::LevelScript* machine : sources.machines) {\n"
    "                if (machine->unit_is_dead(su.node)) dead = true;\n"
    "                if (visible < 0) {\n"
    "                    visible = machine->unit_visible(su.node);\n"
    "                    ai_state = machine->unit_ai_state(su.node);\n"
    "                }\n"
    "            }\n"
    "        }\n"
    "#else\n"
    + THEMES_OLD.replace("        // A unit no machine runs (the menu's): its node's own flag.\n", "") +
    "#endif\n"
    "        // A unit no machine runs (the menu's): its node's own flag.\n")
edit(ITEMS, THEMES_OLD, THEMES_NEW)

# ---- r5labels: the throttle, decided before the labels are built
LABELS_OLD = (
    "    if (!open) {\n"
    "        game_hud.set_ground_labels(labels);\n"
    "        return;\n"
    "    }\n")
LABELS_NEW = (
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    // Torchlight (RG353V, wpd r5labels): while the governor is engaged (level >= 1) the\n"
    "    // labels are re-projected every 2nd frame (level 3: every 3rd); in between the HUD keeps\n"
    "    // the last ones (a label may trail its item by a frame while the camera moves). A full\n"
    "    // frame whenever any of these changed: the labels shut or opened, the HUD's labels\n"
    "    // rebuilt, the dropped items (count, nodes, flying, shown), the targeted item, trigger,\n"
    "    // portal or mimic, the portals' count or state, the nested machines. Level 0: every frame.\n"
    "    {\n"
    "        static const bool wpd_on = tl::core::wpd_r5_labels();\n"
    "        static bool wpd_have = false;\n"
    "        static uint64_t wpd_last = 0;\n"
    "        static unsigned wpd_skipped = 0;\n"
    "        const int wpd_level = wpd_on && open ? tl::core::wpd_r4_level() : 0;\n"
    "        if (wpd_level <= 0) {\n"
    "            wpd_have = false;\n"
    "        } else {\n"
    "            uint64_t h = 1469598103934665603ull;\n"
    "            const auto mix = [&h](uint64_t v) {\n"
    "                h ^= v + 0x9e3779b97f4a7c15ull + (h << 6) + (h >> 2);\n"
    "                h *= 1099511628211ull;\n"
    "            };\n"
    "            mix(static_cast<uint64_t>(reinterpret_cast<uintptr_t>(&game_hud)));\n"
    "            mix(tl::render::GameHud::wpd_labels_epoch());\n"
    "            mix(dropped_items.size());\n"
    "            for (const DroppedWorldItem& d : dropped_items) {\n"
    "                mix(static_cast<uint64_t>(reinterpret_cast<uintptr_t>(d.node)));\n"
    "                mix((d.flying ? 1u : 0u) | (d.presence.visible ? 2u : 0u));\n"
    "            }\n"
    "            mix(static_cast<uint64_t>(static_cast<int64_t>(item_targeted)));\n"
    "            mix(static_cast<uint64_t>(static_cast<int64_t>(trigger_targeted_machine)));\n"
    "            mix(static_cast<uint64_t>(trigger_targeted_node));\n"
    "            mix(static_cast<uint64_t>(static_cast<int64_t>(portal_targeted)));\n"
    "            mix(open_portals.size());\n"
    "            for (const OpenPortal& p : open_portals) mix(p.enabled ? 1u : 0u);\n"
    "            mix(static_cast<uint64_t>(static_cast<int64_t>(mimic_targeted_machine)));\n"
    "            mix(static_cast<uint64_t>(mimic_targeted_node));\n"
    "            mix(nested_scripts.size());\n"
    "            // The camera's place and turn (the round-5 review): a frame is skipped only when the\n"
    "            // labels would land where they are, so they never judder behind a scrolling view.\n"
    "            if (camera != nullptr) {\n"
    "                const Ogre::Vector3 cp = camera->getDerivedPosition();\n"
    "                const Ogre::Quaternion cq = camera->getDerivedOrientation();\n"
    "                const float cf[7] = {cp.x, cp.y, cp.z, cq.w, cq.x, cq.y, cq.z};\n"
    "                for (const float v : cf) mix(static_cast<uint64_t>(static_cast<int64_t>(v * 4096.0f)));\n"
    "            }\n"
    "            const unsigned period = wpd_level >= 3 ? 3u : 2u;\n"
    "            if (wpd_have && h == wpd_last && wpd_skipped + 1 < period) {\n"
    "                ++wpd_skipped;\n"
    "                return;\n"
    "            }\n"
    "            wpd_have = true;\n"
    "            wpd_last = h;\n"
    "            wpd_skipped = 0;\n"
    "        }\n"
    "    }\n"
    "#endif\n"
    + LABELS_OLD)
edit(ITEMS, LABELS_OLD, LABELS_NEW)

# ================================================================ game_hud: the labels' epoch
edit(HUD_H,
     "    void set_ground_labels(const std::vector<GroundLabel>& labels);\n",
     "    void set_ground_labels(const std::vector<GroundLabel>& labels);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    /// Torchlight (RG353V, wpd r5labels): counts every time a HUD's label list was emptied\n"
     "    /// with its slots (the label pool torn down), so a throttled caller lays out again.\n"
     "    static unsigned wpd_labels_epoch();\n"
     "#endif\n")

edit(HUD,
     "    ground_labels_.clear();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    wpb_labels_laid_ = false;\n",
     "    ground_labels_.clear();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    wpb_labels_laid_ = false;\n"
     "    ++wpd_labels_epoch_count;\n")

edit(HUD,
     "void GameHud::set_ground_labels(const std::vector<GroundLabel>& labels) {\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "unsigned GameHud::wpd_labels_epoch() { return wpd_labels_epoch_count; }\n"
     "#endif\n"
     "\n"
     "void GameHud::set_ground_labels(const std::vector<GroundLabel>& labels) {\n")

edit(HUD,
     '#include "core/wpb_r4_switch.h"\n',
     '#include "core/wpb_r4_switch.h"\n'
     '\n'
     'namespace {\n'
     '// Torchlight (RG353V, wpd r5labels): GameHud::wpd_labels_epoch().\n'
     'unsigned wpd_labels_epoch_count = 0;\n'
     '}  // namespace\n')

# ================================================================ r5skills: renderer_unit_skills.cpp
SK = "src/render/renderer_unit_skills.cpp"
edit(SK,
     '#include "render/renderer_impl.h"\n',
     '#include "render/renderer_impl.h"\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '#include "core/wpd_r5_switch.h"\n'
     '#endif\n')

edit(SK,
     "        const std::string name = k->cast.skill;\n"
     "        const tl::core::SkillRunState* state = k->runner.state(name);\n"
     "        if (state != nullptr && !keys.empty()) {\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        // Torchlight (RG353V, wpd r5skills): with no key crossed this frame the block below\n"
     "        // cannot run (its test needs !keys.empty()), so the copy of the skill's name and the\n"
     "        // runner's lookup of it (SkillRunner::state, a pure find) are not made.\n"
     "        static const bool wpd_skills = tl::core::wpd_r5_skills();\n"
     "        const bool wpd_skip = wpd_skills && keys.empty();\n"
     "        const std::string name = wpd_skip ? std::string() : k->cast.skill;\n"
     "        const tl::core::SkillRunState* state = wpd_skip ? nullptr : k->runner.state(name);\n"
     "#else\n"
     "        const std::string name = k->cast.skill;\n"
     "        const tl::core::SkillRunState* state = k->runner.state(name);\n"
     "#endif\n"
     "        if (state != nullptr && !keys.empty()) {\n")
