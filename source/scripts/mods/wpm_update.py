"""wpc round 3 (ArkOS speed): the world update step.

Parts (TL_WPC_OFF=1/all/r3 or a comma list of tags turns them off; TL_WPC_CHECK=1 runs both paths):
  prof     TL_WPC_PROF=1: advance() times each call; the means per frame print with the
           5-second window ('  wpc update ...' lines). Off: no clock reads.
  r3anim   step_near_poses() and advance()'s scene_animations loop walk the enabled
           animation states (a copy) instead of the skeleton's whole state map; the
           animator's EntityAnimation is looked up once per entity, not once per state.
  r3units  step_monster_swings(): the HIT time memoised per unit by mesh + playing (copies
           compared each frame); step_unit_particle_keys(): the tag list memoised the same
           way, and the trigger liveness test against a set of the units' entities built
           once per frame instead of a scan of every unit per trigger.
The switch and the profiler flag: arkos-wip/wpc/src/core/wpc_r3_switch.h.
The build resets the tree before the edits run, so each anchor is applied once.
"""
from _modlib import edit, edit_all  # noqa: F401

A = "#if defined(TL_PLATFORM_ARKOS)\n"
E = "#endif\n"

RW = "src/render/renderer_world.cpp"
RI = "src/render/renderer_items.cpp"
WS = "src/core/world_state.h"

# ---------------------------------------------------------------------------------------------
# includes
edit(RW,
     '#include "render/renderer_impl.h"\n\n#if defined(TL_PLATFORM_ANDROID)\n',
     '#include "render/renderer_impl.h"\n\n' + A +
     '#include "core/wpc_r3_switch.h"\n\n#include <algorithm>\n#include <chrono>\n'
     '#include <unordered_set>\n' + E + '\n#if defined(TL_PLATFORM_ANDROID)\n')
edit(RI,
     '#include "core/wpa_switch.h"\n',
     '#include "core/wpa_switch.h"\n' + A + '#include "core/wpc_r3_switch.h"\n\n#include <cstring>\n' + E)

# ---------------------------------------------------------------------------------------------
# world_state.h: SceneUnit memos (r3units).
edit(WS,
     "        std::string key_animation{};\n        float key_time = -1.0f;\n    };\n",
     "        std::string key_animation{};\n        float key_time = -1.0f;\n" + A +
     "        /// PORT (ArkOS speed, wpc r3units): step_monster_swings()'s `HIT` time for\n"
     "        /// `wpc_hit_mesh` playing `wpc_hit_playing`, and step_unit_particle_keys()'s tag list\n"
     "        /// the same way. Validated by comparing the copies each frame: `mesh` and `playing`\n"
     "        /// are assigned in many places. A manifest never changes once read.\n"
     "        std::string wpc_hit_mesh{};\n"
     "        std::string wpc_hit_playing{};\n"
     "        float wpc_hit_at = -1.0f;\n"
     "        bool wpc_hit_known = false;\n"
     "        std::string wpc_tags_mesh{};\n"
     "        std::string wpc_tags_playing{};\n"
     "        const std::vector<tl::core::AnimationTag>* wpc_tags = nullptr;\n" + E +
     "    };\n")

# ---------------------------------------------------------------------------------------------
# The profiler and the CHECK helpers, before step_near_poses().
PROF_IDS = [
    ("kHead", "head"), ("kLightMap", "light_map"),
    ("kQuests", "quests"), ("kAutomap", "automap"), ("kTips", "tips"),
    ("kHud", "refresh_game_hud"), ("kFollow", "follow_player_animation"),
    ("kNearPoses", "near_poses"), ("kFishing", "fishing"),
    ("kSceneAnims", "scene_animations"), ("kWeaponTrails", "weapon_trails"),
    ("kFidgets", "fidgets"), ("kUnitSounds", "unit_sounds"),
    ("kParticleKeys", "unit_particle_keys"), ("kBreakables", "breakable_shapes"),
    ("kNodeChannels", "node_channels"), ("kPortalSounds", "portal_sounds"),
    ("kParticleTriggers", "particle_triggers"),
    ("kVisibleParticles", "visible_particles"), ("kStepParticles", "step_particles"),
    ("kSpawners", "spawners"), ("kMissiles", "missiles"), ("kSwing", "swing"),
    ("kSkillAnim", "skill_animation"), ("kWornSkills", "worn_skill_managers"),
    ("kMonsterSwings", "monster_swings"), ("kPet", "pet"),
    ("kCameraOpacity", "camera_opacity"), ("kPlayerEffects", "player_effects"),
    ("kUnitEffects", "unit_effects"), ("kUnitSkills", "unit_skills"),
    ("kDrawTrails", "draw_weapon_trails"), ("kVoices", "voices"),
    ("kScript", "script"), ("kFloaties", "floaties"), ("kBars", "update_bars"),
    ("kPendingTalk", "pending_talk"), ("kItemAi", "item_ai"),
    ("kHudVis", "hud_visibility"), ("kLevelItems", "level_items"),
    ("kMerchants", "merchants"), ("kUnitThemes", "unit_themes"),
    ("kGold", "pickup_gold"), ("kGroundLabels", "ground_labels"),
]
enum = "".join(f"    {i},\n" for i, _ in PROF_IDS)
names = "".join(f'    "{n}",\n' for _, n in PROF_IDS)

PROF = (
    A +
    "namespace {\n\n"
    "// PORT (ArkOS speed, wpc r3): the update sub-profiler (TL_WPC_PROF=1). Nanoseconds per call\n"
    "// site, summed over the 5-second window; nothing is read off a clock when it is off.\n"
    "enum WpcProf : int {\n" + enum + "    kWpcProfCount\n};\n\n"
    "const char* const kWpcProfNames[kWpcProfCount] = {\n" + names + "};\n\n"
    "unsigned long long g_wpc_prof_ns[kWpcProfCount] = {};\n\n"
    "class WpcProfScope {\n"
    "public:\n"
    "    explicit WpcProfScope(int id) : id_(id), on_(tl::core::wpc_prof_on()) {\n"
    "        if (on_) t0_ = std::chrono::steady_clock::now();\n"
    "    }\n"
    "    ~WpcProfScope() {\n"
    "        if (!on_) return;\n"
    "        const auto spent = std::chrono::steady_clock::now() - t0_;\n"
    "        g_wpc_prof_ns[id_] += static_cast<unsigned long long>(\n"
    "            std::chrono::duration_cast<std::chrono::nanoseconds>(spent).count());\n"
    "    }\n"
    "    WpcProfScope(const WpcProfScope&) = delete;\n"
    "    WpcProfScope& operator=(const WpcProfScope&) = delete;\n\n"
    "private:\n"
    "    int id_;\n"
    "    bool on_;\n"
    "    std::chrono::steady_clock::time_point t0_{};\n"
    "};\n\n"
    "// The window's means, ms per frame, in advance()'s order; then the ten largest and what\n"
    "// the timed calls leave of the update.\n"
    "void wpc_prof_log(double frames, unsigned long long advance_us) {\n"
    "    const double n = frames > 0.0 ? frames : 1.0;\n"
    "    const auto ms = [n](unsigned long long ns) { return static_cast<double>(ns) / n / 1e6; };\n"
    "    unsigned long long sum = 0;\n"
    "    char line[512];\n"
    "    int at = 0;\n"
    "    for (int i = 0; i < kWpcProfCount; ++i) {\n"
    "        sum += g_wpc_prof_ns[i];\n"
    "        if (at == 0) at = std::snprintf(line, sizeof line, \"  wpc update:\");\n"
    "        if (at > 0 && at < static_cast<int>(sizeof line)) {\n"
    "            at += std::snprintf(line + at, sizeof line - static_cast<size_t>(at), \" %s %.3f;\",\n"
    "                                kWpcProfNames[i], ms(g_wpc_prof_ns[i]));\n"
    "        }\n"
    "        if ((i % 8) == 7 || i + 1 == kWpcProfCount) {\n"
    "            TL_LOG_INFO(\"%s\", line);\n"
    "            at = 0;\n"
    "        }\n"
    "    }\n"
    "    int order[kWpcProfCount];\n"
    "    for (int i = 0; i < kWpcProfCount; ++i) order[i] = i;\n"
    "    std::stable_sort(order, order + kWpcProfCount, [](int a, int b) {\n"
    "        return g_wpc_prof_ns[a] > g_wpc_prof_ns[b];\n"
    "    });\n"
    "    at = std::snprintf(line, sizeof line, \"  wpc update top:\");\n"
    "    for (int k = 0; k < 10 && at > 0 && at < static_cast<int>(sizeof line); ++k) {\n"
    "        at += std::snprintf(line + at, sizeof line - static_cast<size_t>(at), \" %s %.3f;\",\n"
    "                            kWpcProfNames[order[k]], ms(g_wpc_prof_ns[order[k]]));\n"
    "    }\n"
    "    TL_LOG_INFO(\"%s\", line);\n"
    "    const double advance_ms = static_cast<double>(advance_us) / n / 1000.0;\n"
    "    TL_LOG_INFO(\"  wpc update: timed %.3f ms of %.3f ms, untimed %.3f ms\", ms(sum),\n"
    "                advance_ms, advance_ms - ms(sum));\n"
    "}\n\n"
    "void wpc_prof_reset() {\n"
    "    for (unsigned long long& ns : g_wpc_prof_ns) ns = 0;\n"
    "}\n\n"
    "// TL_WPC_CHECK (r3anim): the enabled list against the full map's enabled states.\n"
    "void wpc_check_enabled(const Ogre::AnimationStateSet* states,\n"
    "                       const std::vector<Ogre::AnimationState*>& fast, const char* where) {\n"
    "    static unsigned reported = 0;\n"
    "    if (reported >= 8) return;\n"
    "    std::vector<Ogre::AnimationState*> slow;\n"
    "    for (const auto& entry : states->getAnimationStates()) {\n"
    "        if (entry.second->getEnabled()) slow.push_back(entry.second);\n"
    "    }\n"
    "    std::vector<Ogre::AnimationState*> mine = fast;\n"
    "    std::sort(slow.begin(), slow.end());\n"
    "    std::sort(mine.begin(), mine.end());\n"
    "    if (slow == mine) return;\n"
    "    ++reported;\n"
    "    TL_LOG_WARN(\"wpc check r3anim (%s): %zu enabled in the map, %zu in the enabled list\",\n"
    "                where, slow.size(), mine.size());\n"
    "}\n\n"
    "void wpc_check_owned(bool fast, bool slow, const char* name) {\n"
    "    static unsigned reported = 0;\n"
    "    if (fast == slow || reported >= 8) return;\n"
    "    ++reported;\n"
    "    TL_LOG_WARN(\"wpc check r3anim: animator ownership of '%s' %d, upstream %d\", name,\n"
    "                fast ? 1 : 0, slow ? 1 : 0);\n"
    "}\n\n"
    "}  // namespace\n\n"
    "#define TL_WPC_PROF(id) const WpcProfScope wpc_prof_scope_(id)\n"
    "#else\n"
    "#define TL_WPC_PROF(id) static_cast<void>(0)\n" + E + "\n"
)

edit(RW,
     "// `CLevel::updateCharacterAnimation(dt, speed, player)`:\n",
     PROF + "// `CLevel::updateCharacterAnimation(dt, speed, player)`:\n")

# ---------------------------------------------------------------------------------------------
# r3anim: step_near_poses().
NEAR_OLD = (
    "                                         : std::string();\n"
    "    for (Ogre::Entity* entity : animated()) {\n"
    "        Ogre::AnimationStateSet* states = entity->getAllAnimationStates();\n"
    "        if (states == nullptr) continue;\n"
    "        for (const auto& entry : states->getAnimationStates()) {\n"
    "            if (!entry.second->getEnabled()) continue;\n"
    "            const float was = entry.second->getTimePosition();\n"
    "            entry.second->addTime(level_delta * rate);\n"
)
NEAR_NEW = (
    "                                         : std::string();\n" + A +
    "    // PORT (ArkOS speed, wpc r3anim): the enabled states only (a copy: the list must not\n"
    "    // change under the walk), subject then equipment as animated() lists them, with no\n"
    "    // vector built. Each state's addTime() touches that state alone, so the order within an\n"
    "    // entity (the map's by name, here the list's) changes nothing; one state is the player's.\n"
    "    if (tl::core::wpc_r3_anim()) {\n"
    "        static std::vector<Ogre::AnimationState*> scratch;\n"
    "        const auto step = [&](Ogre::Entity* entity) {\n"
    "            Ogre::AnimationStateSet* states = entity->getAllAnimationStates();\n"
    "            if (states == nullptr) return;\n"
    "            const auto& enabled = states->getEnabledAnimationStates();\n"
    "            scratch.assign(enabled.begin(), enabled.end());\n"
    "            if (tl::core::wpc_r3_check()) wpc_check_enabled(states, scratch, \"near poses\");\n"
    "            for (Ogre::AnimationState* state : scratch) {\n"
    "                if (!state->getEnabled()) continue;\n"
    "                const float was = state->getTimePosition();\n"
    "                state->addTime(level_delta * rate);\n"
    "                const float now = state->getTimePosition();\n"
    "                if (entity == subject && !player_state.empty() &&\n"
    "                    state->getAnimationName() == player_state && was != now) {\n"
    "                    count_player_footsteps(was, now);\n"
    "                }\n"
    "            }\n"
    "        };\n"
    "        if (subject) step(subject);\n"
    "        for (Ogre::Entity* entity : equipment) step(entity);\n"
    "        return;\n"
    "    }\n" + E +
    NEAR_OLD[len("                                         : std::string();\n"):]
)
edit(RW, NEAR_OLD, NEAR_NEW)

# r3anim: advance()'s scene_animations loop (and its profiler scope).
SCENE_OLD = (
    "        for (const SceneAnimation& animation : scene_animations) {\n"
    "            if (animation.room_piece && !room_piece_in_view(animation.entity)) continue;\n"
    "            const bool modelled = step_entity_animation(animation.entity, world_delta);\n"
    "            if (Ogre::AnimationStateSet* states = animation.entity->getAllAnimationStates()) {\n"
    "                for (const auto& entry : states->getAnimationStates()) {\n"
    "                    if (!entry.second->getEnabled()) continue;\n"
    "                    if (modelled && animator_owns(animation.entity, entry.second)) continue;\n"
    "                    entry.second->addTime(world_delta * animation.rate);\n"
    "                }\n"
    "            }\n"
    "        }\n"
)
SCENE_NEW = (
    "        {\n"
    "        TL_WPC_PROF(kSceneAnims);\n" + A +
    "        // PORT (ArkOS speed, wpc r3anim): the enabled states (a copy), and the animator's\n"
    "        // record found once per entity (animator_owns() found it again for every state).\n"
    "        static std::vector<Ogre::AnimationState*> wpc_scratch;\n"
    "        if (tl::core::wpc_r3_anim()) {\n"
    "            for (const SceneAnimation& animation : scene_animations) {\n"
    "                if (animation.room_piece && !room_piece_in_view(animation.entity)) continue;\n"
    "                const bool modelled = step_entity_animation(animation.entity, world_delta);\n"
    "                Ogre::AnimationStateSet* states = animation.entity->getAllAnimationStates();\n"
    "                if (states == nullptr) continue;\n"
    "                const std::vector<Ogre::AnimationState*>* owned = nullptr;\n"
    "                if (modelled) {\n"
    "                    const auto record = entity_animations.find(animation.entity);\n"
    "                    if (record != entity_animations.end()) owned = &record->second.states;\n"
    "                }\n"
    "                const auto& enabled = states->getEnabledAnimationStates();\n"
    "                wpc_scratch.assign(enabled.begin(), enabled.end());\n"
    "                const bool check = tl::core::wpc_r3_check();\n"
    "                if (check) wpc_check_enabled(states, wpc_scratch, \"scene animations\");\n"
    "                for (Ogre::AnimationState* state : wpc_scratch) {\n"
    "                    if (!state->getEnabled()) continue;\n"
    "                    const bool owns = owned != nullptr &&\n"
    "                                      std::find(owned->begin(), owned->end(), state) != owned->end();\n"
    "                    if (check) {\n"
    "                        wpc_check_owned(owns, modelled && animator_owns(animation.entity, state),\n"
    "                                        state->getAnimationName().c_str());\n"
    "                    }\n"
    "                    if (owns) continue;\n"
    "                    state->addTime(world_delta * animation.rate);\n"
    "                }\n"
    "            }\n"
    "        } else\n" + E +
    SCENE_OLD +
    "        }\n"
)
edit(RW, SCENE_OLD, SCENE_NEW)


# ---------------------------------------------------------------------------------------------
# The profiler's scopes in advance(): each statement group in its own block.
def wrap(old, tag):
    lines = old.split("\n")
    assert lines[-1] == ""
    indent = len(lines[0]) - len(lines[0].lstrip(" "))
    pad = " " * indent
    body = "".join(f"{pad}    {ln[indent:]}\n" if ln else "\n" for ln in lines[:-1])
    edit(RW, old, f"{pad}{{\n{pad}    TL_WPC_PROF({tag});\n{body}{pad}}}\n")


wrap("    step_headless_sections();\n    step_cinematic_music(delta);\n    step_music_objects(delta);\n",
     "kHead")
edit(RW, "    step_light_map(delta);\n    // A quest finished by a script",
     "    {\n        TL_WPC_PROF(kLightMap);\n        step_light_map(delta);\n    }\n"
     "    // A quest finished by a script")
wrap("    pay_quest_completions();\n    deliver_quest_notices();\n", "kQuests")
wrap("        step_automap_icons();\n        automap.update(subject_node->getPosition(), delta);\n",
     "kAutomap")
wrap("    queue_player_update_tips();\n    queue_menu_tips();\n    queue_pet_bag_tip();\n"
     "    step_tips();\n", "kTips")
edit(RW, "    refresh_game_hud();\n\n    // The held attack button",
     "    {\n        TL_WPC_PROF(kHud);\n        refresh_game_hud();\n    }\n\n"
     "    // The held attack button")
wrap("    step_player_death(level_delta);\n    follow_player_animation();\n", "kFollow")
wrap("        step_near_poses(level_delta, rate);\n", "kNearPoses")
wrap("        update_fishing_gear();\n        refresh_fishing_screen();\n", "kFishing")
wrap("        step_weapon_trails(level_delta, world_delta);\n", "kWeaponTrails")
wrap("        step_fidgets(level_delta, world_delta);\n", "kFidgets")
wrap("        step_unit_sounds();\n", "kUnitSounds")
wrap("        step_unit_particle_keys();\n", "kParticleKeys")
wrap("        step_breakable_shapes();\n", "kBreakables")
wrap("        step_node_channels(level_delta);\n", "kNodeChannels")
wrap("        step_portal_sounds();\n", "kPortalSounds")
wrap("        update_particle_triggers();\n", "kParticleTriggers")
wrap("        update_visible_particles(false);\n", "kVisibleParticles")
wrap("        step_particles(world_delta);\n", "kStepParticles")
wrap("        step_spawners(world_delta);\n", "kSpawners")
wrap("        step_missiles(world_delta);\n", "kMissiles")
wrap("        step_swing(level_delta);\n", "kSwing")
wrap("        step_skill_animation(level_delta);\n", "kSkillAnim")
wrap("        update_worn_skill_managers(level_delta);\n", "kWornSkills")
wrap("        step_monster_swings(world_delta);\n", "kMonsterSwings")
wrap("        step_pet();\n", "kPet")
edit(RW, "    if (player_control) step_player_camera_opacity(paused ? 0.0f : level_delta);\n",
     "    if (player_control) {\n        TL_WPC_PROF(kCameraOpacity);\n"
     "        step_player_camera_opacity(paused ? 0.0f : level_delta);\n    }\n")
wrap("        update_player_effects(level_delta);\n", "kPlayerEffects")
wrap("        update_unit_effects(level_delta);\n", "kUnitEffects")
wrap("        step_unit_skills(level_delta);\n", "kUnitSkills")
wrap("        draw_weapon_trails();\n", "kDrawTrails")
wrap("    step_voices(delta);\n", "kVoices")
edit(RW,
     "        const tl::core::SectionScope timed(tl::core::Section::Script);\n"
     "        const unsigned long long s0 = root->getTimer()->getMicroseconds();\n",
     "        const tl::core::SectionScope timed(tl::core::Section::Script);\n"
     "        TL_WPC_PROF(kScript);\n"
     "        const unsigned long long s0 = root->getTimer()->getMicroseconds();\n")
wrap("    step_floaties(delta);\n", "kFloaties")
wrap("    hud.update_bars(delta);\n", "kBars")
wrap("    step_pending_talk();\n", "kPendingTalk")
edit(RW, "    if (!paused) step_item_ai(world_delta);\n",
     "    if (!paused) {\n        TL_WPC_PROF(kItemAi);\n        step_item_ai(world_delta);\n    }\n")
wrap("    step_hud_visibility();\n", "kHudVis")
edit(RW, "    if (!paused) step_level_items(world_delta);\n",
     "    if (!paused) {\n        TL_WPC_PROF(kLevelItems);\n        step_level_items(world_delta);\n    }\n")
wrap("    step_merchants(world_delta);\n", "kMerchants")
wrap("    step_unit_themes();\n", "kUnitThemes")
wrap("    auto_pickup_gold();\n", "kGold")
wrap("    step_ground_labels();\n", "kGroundLabels")

# The window's log and reset, in Renderer::run().
edit(RW,
     "                    ms(m.frame_phases.draw));\n",
     "                    ms(m.frame_phases.draw));\n" + A +
     "                if (tl::core::wpc_prof_on()) wpc_prof_log(n, m.prof_advance_us);\n" + E)
edit(RW,
     "            m.prof_submit_us = m.prof_script_us = m.prof_skin_us = 0;\n",
     "            m.prof_submit_us = m.prof_script_us = m.prof_skin_us = 0;\n" + A +
     "            wpc_prof_reset();\n" + E)

# ---------------------------------------------------------------------------------------------
# r3units: step_unit_particle_keys(): the liveness test and the tag list.
LIVE_OLD = (
    "    for (size_t i = 0; i < unit_particle_triggers.size();) {\n"
    "        UnitParticleTrigger& held = unit_particle_triggers[i];\n"
    "        const bool live =\n"
    "            std::any_of(scene_units.begin(), scene_units.end(),\n"
    "                        [&held](const auto& e) { return e.second.entity == held.entity; });\n"
)
LIVE_NEW = (
    A +
    "    // PORT (ArkOS speed, wpc r3units): the units' entities in a set, once a frame, rather\n"
    "    // than every unit scanned for every trigger. Nothing in the walk adds or removes a unit.\n"
    "    static std::unordered_set<const Ogre::Entity*> wpc_live;\n"
    "    const bool wpc_set = tl::core::wpc_r3_units() && !unit_particle_triggers.empty();\n"
    "    if (wpc_set) {\n"
    "        wpc_live.clear();\n"
    "        for (const auto& e : scene_units) wpc_live.insert(e.second.entity);\n"
    "    }\n" + E +
    "    for (size_t i = 0; i < unit_particle_triggers.size();) {\n"
    "        UnitParticleTrigger& held = unit_particle_triggers[i];\n" + A +
    "        bool live = false;\n"
    "        if (wpc_set) {\n"
    "            live = wpc_live.count(held.entity) != 0;\n"
    "            if (tl::core::wpc_r3_check()) {\n"
    "                static unsigned reported = 0;\n"
    "                const bool slow = std::any_of(\n"
    "                    scene_units.begin(), scene_units.end(),\n"
    "                    [&held](const auto& e) { return e.second.entity == held.entity; });\n"
    "                if (slow != live && reported < 8) {\n"
    "                    ++reported;\n"
    "                    TL_LOG_WARN(\"wpc check r3units: trigger liveness %d, upstream %d\",\n"
    "                                live ? 1 : 0, slow ? 1 : 0);\n"
    "                }\n"
    "            }\n"
    "        } else {\n"
    "            live = std::any_of(scene_units.begin(), scene_units.end(),\n"
    "                               [&held](const auto& e) { return e.second.entity == held.entity; });\n"
    "        }\n"
    "#else\n"
    "        const bool live =\n"
    "            std::any_of(scene_units.begin(), scene_units.end(),\n"
    "                        [&held](const auto& e) { return e.second.entity == held.entity; });\n" +
    E
)
edit(RW, LIVE_OLD, LIVE_NEW)

TAGS_OLD = (
    "        unit.key_time = now;\n"
    "        if (now == was) continue;\n"
    "        const std::vector<tl::core::AnimationTag>& tags =\n"
    "            manifest_for(unit.mesh).tags_for(unit.playing);\n"
)
TAGS_NEW = (
    "        unit.key_time = now;\n"
    "        if (now == was) continue;\n" + A +
    "        // PORT (ArkOS speed, wpc r3units): the list memoised per unit by mesh + playing\n"
    "        // (copies compared: both are assigned in many places). The manifests are never\n"
    "        // dropped and never change, so the list's address is stable.\n"
    "        const std::vector<tl::core::AnimationTag>* wpc_tags = nullptr;\n"
    "        if (tl::core::wpc_r3_units()) {\n"
    "            if (unit.wpc_tags == nullptr || unit.wpc_tags_mesh != unit.mesh ||\n"
    "                unit.wpc_tags_playing != unit.playing) {\n"
    "                unit.wpc_tags = &manifest_for(unit.mesh).tags_for(unit.playing);\n"
    "                unit.wpc_tags_mesh = unit.mesh;\n"
    "                unit.wpc_tags_playing = unit.playing;\n"
    "            } else if (tl::core::wpc_r3_check()) {\n"
    "                static unsigned reported = 0;\n"
    "                const std::vector<tl::core::AnimationTag>* slow =\n"
    "                    &manifest_for(unit.mesh).tags_for(unit.playing);\n"
    "                if (slow != unit.wpc_tags && reported < 8) {\n"
    "                    ++reported;\n"
    "                    TL_LOG_WARN(\"wpc check r3units: tags of %s '%s' memo differs\",\n"
    "                                unit.mesh.c_str(), unit.playing.c_str());\n"
    "                }\n"
    "            }\n"
    "            wpc_tags = unit.wpc_tags;\n"
    "        } else {\n"
    "            wpc_tags = &manifest_for(unit.mesh).tags_for(unit.playing);\n"
    "        }\n"
    "        const std::vector<tl::core::AnimationTag>& tags = *wpc_tags;\n"
    "#else\n"
    "        const std::vector<tl::core::AnimationTag>& tags =\n"
    "            manifest_for(unit.mesh).tags_for(unit.playing);\n" + E
)
edit(RW, TAGS_OLD, TAGS_NEW)

# r3units: step_monster_swings(): the HIT time.
HIT_OLD = "        const float hit_at = manifest_for(unit.mesh).seconds_of(unit.playing, \"HIT\", -1.0f);\n"
HIT_NEW = (
    A +
    "        // PORT (ArkOS speed, wpc r3units): memoised per unit by mesh + playing (copies\n"
    "        // compared each frame); a manifest never changes once read.\n"
    "        float hit_at = -1.0f;\n"
    "        if (tl::core::wpc_r3_units()) {\n"
    "            if (!unit.wpc_hit_known || unit.wpc_hit_mesh != unit.mesh ||\n"
    "                unit.wpc_hit_playing != unit.playing) {\n"
    "                unit.wpc_hit_at = manifest_for(unit.mesh).seconds_of(unit.playing, \"HIT\", -1.0f);\n"
    "                unit.wpc_hit_mesh = unit.mesh;\n"
    "                unit.wpc_hit_playing = unit.playing;\n"
    "                unit.wpc_hit_known = true;\n"
    "            } else if (tl::core::wpc_r3_check()) {\n"
    "                static unsigned reported = 0;\n"
    "                const float slow = manifest_for(unit.mesh).seconds_of(unit.playing, \"HIT\", -1.0f);\n"
    "                if (std::memcmp(&slow, &unit.wpc_hit_at, sizeof slow) != 0 && reported < 8) {\n"
    "                    ++reported;\n"
    "                    TL_LOG_WARN(\"wpc check r3units: HIT of %s '%s' %.4f, upstream %.4f\",\n"
    "                                unit.mesh.c_str(), unit.playing.c_str(),\n"
    "                                static_cast<double>(unit.wpc_hit_at), static_cast<double>(slow));\n"
    "                }\n"
    "            }\n"
    "            hit_at = unit.wpc_hit_at;\n"
    "        } else {\n"
    "            hit_at = manifest_for(unit.mesh).seconds_of(unit.playing, \"HIT\", -1.0f);\n"
    "        }\n"
    "#else\n" + HIT_OLD + E
)
edit(RI, HIT_OLD, HIT_NEW)
