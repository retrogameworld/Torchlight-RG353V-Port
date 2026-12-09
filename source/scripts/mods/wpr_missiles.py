"""wpa round 4 (RG353V): combat CPU work with identical results.

r4missiles: World::step_missiles builds its MissileWorld (nine std::functions) once a call, not
            once a missile; the sweep's four vectors are reused scratch.
r4sweeps:   unit_collider_sweeps resolves node id -> drawn entity from a memo built in one walk of
            `scene_units` and `spawned` per step_missiles call (dropped after every harm, every
            hit/death/finish of a missile), not with a hash map and two full walks per sweep.
r4effects:  a unit's effect tick without the two `live_effects_of_type` vectors, the second
            unit_of() copy and the second unit_effects() lookup.
Switch: core/wpa_r4_switch.h (TL_WPA_OFF, TL_WPA_CHECK).
"""
from _modlib import edit

# ---------------------------------------------------------------- world.h
edit("src/core/world.h",
     "    void step_missiles(float delta);\n    void clear_missiles();\n",
     """    void step_missiles(float delta);
#if defined(TL_PLATFORM_ARKOS)
    /// Torchlight (RG353V, wpa r4 'missiles'): step_missiles() with its MissileWorld built once
    /// a call and the sweep's scratch reused (core/wpa_r4_switch.h).
    void step_missiles_r4(float delta);
    /// wpa r4 'sweeps': each unit's drawn entity for unit_collider_sweeps(), by node id, from
    /// one walk of `spawned` then `scene_units` (the last of each id kept: the last placed one,
    /// else the last spawned one, as the upstream walk picks). Used only while `use` (inside
    /// step_missiles_r4()); `built` is dropped wherever units can appear, vanish or change body.
    /// `seen` stamps an id's first use in one sweep: a repeated id resolves to nothing, as the
    /// upstream map (first index only) does.
    struct WpaColliderMemo {
        struct Row {
            int64_t id = 0;
            Ogre::Entity* entity = nullptr;
            uint32_t seen = 0;
        };
        bool use = false;
        bool built = false;
        uint32_t stamp = 0;
        std::vector<Row> rows;
    };
    WpaColliderMemo wpa_collider_memo;
#endif
    void clear_missiles();
""")

edit("src/core/world.h",
     """    bool unit_update_effects(tl::core::LevelScript* machine, int64_t node, float dt,
                             std::vector<tl::core::ScriptEvent>& events);
""",
     """    bool unit_update_effects(tl::core::LevelScript* machine, int64_t node, float dt,
                             std::vector<tl::core::ScriptEvent>& events);
#if defined(TL_PLATFORM_ARKOS)
    /// wpa r4 'effects': the same with the caller's manager and name, no per-type vectors.
    bool unit_update_effects_r4(tl::core::LevelScript* machine, int64_t node, float dt,
                                std::vector<tl::core::ScriptEvent>& events,
                                tl::core::EffectManager* effects, const std::string& unit);
#endif
""")

# ---------------------------------------------------------------- effect_manager
edit("src/core/effect_manager.h",
     "    std::vector<LiveEffect*> live_effects_of_type(int type);\n",
     """    std::vector<LiveEffect*> live_effects_of_type(int type);
#if defined(TL_PLATFORM_ARKOS)
    /// wpa r4: whether any held effect of `type` has expired() == `expired`, in the walk
    /// live_effects_of_type() makes, without its vector.
    bool any_live_of_type(int type, bool expired) const;
#endif
""")

edit("src/core/effect_manager.cpp",
     """// PORT: a list's entry by index.
LiveEffect* EffectManager::live_effect_at(""",
     """#if defined(TL_PLATFORM_ARKOS)
bool EffectManager::any_live_of_type(int type, bool expired) const {
    for (const std::vector<LiveEffect>& list : lists_) {
        for (const LiveEffect& live : list) {
            if (live.effect.type == type && live.expired() == expired) return true;
        }
    }
    return false;
}
#endif

// PORT: a list's entry by index.
LiveEffect* EffectManager::live_effect_at(""")

# ---------------------------------------------------------------- world_unit_effects.cpp
edit("src/core/world_unit_effects.cpp",
     '#include "core/world.h"\n',
     '#include "core/world.h"\n#if defined(TL_PLATFORM_ARKOS)\n#include "core/wpa_r4_switch.h"\n\n#include <cstdio>\n#endif\n')

edit("src/core/world_unit_effects.cpp",
     """    const std::string unit = machine->unit_of(node);
    std::vector<tl::core::ScriptEvent> events;
    const bool expired_summon = unit_update_effects(machine, node, dt, events);
""",
     """    const std::string unit = machine->unit_of(node);
    std::vector<tl::core::ScriptEvent> events;
#if defined(TL_PLATFORM_ARKOS)
    // wpa r4 'effects': the manager and name just looked up, handed on (nothing between).
    const bool expired_summon = tl::core::wpa_r4_effects()
                                    ? unit_update_effects_r4(machine, node, dt, events, effects, unit)
                                    : unit_update_effects(machine, node, dt, events);
#else
    const bool expired_summon = unit_update_effects(machine, node, dt, events);
#endif
""")

edit("src/core/world_unit_effects.cpp",
     """// `CCharacter::applyDamageEffects` past its roll.
void World::apply_damage_status(""",
     """#if defined(TL_PLATFORM_ARKOS)
// wpa r4 'effects': unit_update_effects() line for line, with the manager and name its caller
// already holds, and the summon/stun tests asked without building the per-type vectors.
bool World::unit_update_effects_r4(tl::core::LevelScript* machine, int64_t node, float dt,
                                   std::vector<tl::core::ScriptEvent>& events,
                                   tl::core::EffectManager* effects, const std::string& unit) {
    if (effects == nullptr) return false;
    effects->update_effects(dt);
    tl::core::Vec3 feet;
    if (machine->unit_position(node, feet)) {
        play_effect_fx(*effects, ogre::Vector3(feet.x, feet.y + machine->unit_radius(node), feet.z),
                       unit);
    }
    const bool expired_summon = effects->any_live_of_type(kSummonDuration, true);
    const bool stunned = effects->any_live_of_type(kStun, false);
    if (tl::core::wpa_r4_check()) {
        bool old_summon = false;
        bool old_stunned = false;
        for (tl::core::LiveEffect* live : effects->live_effects_of_type(kSummonDuration)) {
            if (live->expired()) old_summon = true;
        }
        for (tl::core::LiveEffect* live : effects->live_effects_of_type(kStun)) {
            if (!live->expired()) old_stunned = true;
        }
        int& reports = tl::core::wpa_r4_check_reports();
        if ((old_summon != expired_summon || old_stunned != stunned) && reports < 8) {
            ++reports;
            TL_LOG_INFO("wpa r4 check: effects of %s: summon %d/%d stun %d/%d", unit.c_str(),
                        old_summon ? 1 : 0, expired_summon ? 1 : 0, old_stunned ? 1 : 0,
                        stunned ? 1 : 0);
            std::fprintf(stderr, "wpa r4 check: effects of %s: summon %d/%d stun %d/%d\\n",
                         unit.c_str(), old_summon ? 1 : 0, expired_summon ? 1 : 0,
                         old_stunned ? 1 : 0, stunned ? 1 : 0);
        }
    }
    machine->knock_back_unit(
        node,
        knock_back_push(*effects, effects->effect_value(kPercentKnockBackResistance), dt, unit));
    convert_held_statuses(machine->unit_ai(node), effects, unit);
    const bool stun_changed = machine->set_unit_stunned(node, stunned, quest_log.state(), events);
    if (SceneUnit* drawn = scene_unit_of(machine, node)) {
        load_unit_themes();
        if (stunned && stun_changed) {
            drawn->themes.themes.add_unit_theme("STUNNED", &unit_themes);
        } else if (!stunned && drawn->themes.themes.has_unit_theme("STUNNED", &unit_themes)) {
            drawn->themes.themes.remove_unit_theme("STUNNED", &unit_themes);
        }
    }
    return expired_summon;
}
#endif

// `CCharacter::applyDamageEffects` past its roll.
void World::apply_damage_status(""")

# ---------------------------------------------------------------- world_missiles.cpp
edit("src/core/world_missiles.cpp",
     '#include "core/section_profile.h"\n#include "core/world.h"\n',
     '#include "core/section_profile.h"\n#include "core/world.h"\n#if defined(TL_PLATFORM_ARKOS)\n#include "core/wpa_r4_switch.h"\n\n#include <cstdio>\n#include <cstring>\n#endif\n')

MISSILES_R4 = r'''#if defined(TL_PLATFORM_ARKOS)
namespace {

/// wpa r4: a sweep's working vectors, kept from one sweep to the next.
struct WpaSweepScratch {
    std::vector<const tl::core::LevelScript::Reachable*> met;
    std::vector<int64_t> ids;
    std::vector<float> swept;
    std::vector<char> drawn;
};

/// step_missiles()' `world.sweep` line for line, its vectors in `s`.
bool wpa_missile_sweep(World& w, const std::vector<tl::core::LevelScript::Reachable>& candidates,
                       const tl::core::Vec3& from, const tl::core::Vec3& to, float radius,
                       bool objects, const std::vector<int64_t>& ignore, tl::core::Vec3& centre,
                       tl::core::Vec3& normal, int64_t& unit, WpaSweepScratch& s) {
    float best = 2.0f;
    unit = 0;
    std::vector<const tl::core::LevelScript::Reachable*>& met = s.met;
    std::vector<int64_t>& ids = s.ids;
    met.clear();
    ids.clear();
    met.reserve(candidates.size());
    ids.reserve(candidates.size());
    for (const auto& u : candidates) {
        if (std::find(ignore.begin(), ignore.end(), u.id) != ignore.end()) continue;
        met.push_back(&u);
        ids.push_back(u.id);
    }
    std::vector<float>& swept = s.swept;
    std::vector<char>& drawn = s.drawn;
    w.unit_collider_sweeps(ids, from, to, radius, swept, drawn);
    for (size_t k = 0; k < met.size(); ++k) {
        const float t = drawn[k] != 0 ? swept[k]
                                      : sphere_sweep_t(from, to, radius, met[k]->center,
                                                       met[k]->radius);
        if (t < best) {
            best = t;
            unit = met[k]->id;
        }
    }
    for (const World::BreakableWorld& b : w.breakables) {
        if (b.node == nullptr || !b.state.usable || !b.has_collision) continue;
        if (std::find(ignore.begin(), ignore.end(), b.id) != ignore.end()) continue;
        tl::core::Vec3 box_low;
        tl::core::Vec3 box_high;
        if (!w.collision.group_bounds(b.id, box_low, box_high)) continue;
        const float t = box_sweep_t(from, to, radius, box_low, box_high);
        if (t < best) {
            best = t;
            unit = b.id;
        }
    }
    if (!w.collision.empty()) {
        w.collision.sort_for_collision_by_points(from, to, radius);
        tl::core::CollisionHit hit;
        if (w.collision.pre_sorted_sphere_collision(from, to, radius, objects, hit)) {
            const tl::core::Vec3 d = to - from;
            const tl::core::Vec3 m = hit.centre - from;
            const float len2 = d.x * d.x + d.y * d.y + d.z * d.z;
            const float t =
                len2 > 0.0f ? std::sqrt((m.x * m.x + m.y * m.y + m.z * m.z) / len2) : 0.0f;
            if (t < best) {
                unit = w.standing_breakable(hit.group) != nullptr ? hit.group : 0;
                centre = hit.centre;
                normal = hit.normal;
                return true;
            }
        }
    }
    if (!(best <= 1.0f)) return false;
    const tl::core::Vec3 d = to - from;
    centre = {from.x + d.x * best, from.y + d.y * best, from.z + d.z * best};
    for (const auto& u : candidates) {
        if (u.id != unit) continue;
        const tl::core::Vec3 n = centre - u.center;
        const float l = std::sqrt(n.x * n.x + n.y * n.y + n.z * n.z);
        normal = l > 0.0f ? tl::core::Vec3{n.x / l, n.y / l, n.z / l}
                          : tl::core::Vec3{0.0f, 1.0f, 0.0f};
    }
    return true;
}

bool wpa_same_vec(const tl::core::Vec3& a, const tl::core::Vec3& b) {
    return std::memcmp(&a.x, &b.x, sizeof(float)) == 0 &&
           std::memcmp(&a.y, &b.y, sizeof(float)) == 0 &&
           std::memcmp(&a.z, &b.z, sizeof(float)) == 0;
}

}  // namespace

// wpa r4 'missiles': step_missiles() with the same calls in the same order; only the hooks are
// made once and read the missile in hand through `ctx`.
void World::step_missiles_r4(float delta) {
    dispose_transient_particles(delta);
    flush_item_interacts();
    if (missiles.empty() || !(delta > 0.0f)) return;

    // The collider memo lives only for this call (r4sweeps); built on the first sweep.
    struct MemoScope {
        WpaColliderMemo& memo;
        MemoScope(WpaColliderMemo& m, bool on) : memo(m) {
            memo.use = on;
            memo.built = false;
        }
        ~MemoScope() {
            memo.use = false;
            memo.built = false;
        }
        MemoScope(const MemoScope&) = delete;
        MemoScope& operator=(const MemoScope&) = delete;
    } scope(wpa_collider_memo, tl::core::wpa_r4_sweeps());
    WpaColliderMemo& memo = wpa_collider_memo;

    MissilePools pools;
    struct Context {
        FlyingMissile* flying = nullptr;
        std::vector<tl::core::LevelScript::Reachable>* candidates = nullptr;
        ogre::Vector3 struck_at = ogre::Vector3::ZERO;
        bool with_player = false;
        WpaSweepScratch scratch;
    } ctx;

    tl::core::MissileWorld world;
    world.unit = [&ctx](int64_t id, tl::core::Vec3& c, float& r, bool& alive) {
        return missile_unit(*ctx.candidates, id, c, r, alive);
    };
    world.closest_target = [&ctx](const tl::core::Vec3& at, const tl::core::Vec3& fwd, float angle,
                                  float sight) {
        return missile_closest(*ctx.candidates, at, fwd, angle, sight);
    };
    world.sweep = [this, &ctx, &memo](const tl::core::Vec3& from, const tl::core::Vec3& to,
                                      float radius, bool objects, const std::vector<int64_t>& ignore,
                                      tl::core::Vec3& centre, tl::core::Vec3& normal,
                                      int64_t& unit) {
        if (!tl::core::wpa_r4_check()) {
            return wpa_missile_sweep(*this, *ctx.candidates, from, to, radius, objects, ignore,
                                     centre, normal, unit, ctx.scratch);
        }
        // TL_WPA_CHECK: the upstream way first (fresh vectors, the full entity walk), then this
        // one; the level's sort is redone with the same arguments, so either leaves it alike.
        tl::core::Vec3 old_centre = centre;
        tl::core::Vec3 old_normal = normal;
        int64_t old_unit = 0;
        const bool used = memo.use;
        memo.use = false;
        WpaSweepScratch fresh;
        const bool old_hit = wpa_missile_sweep(*this, *ctx.candidates, from, to, radius, objects,
                                               ignore, old_centre, old_normal, old_unit, fresh);
        memo.use = used;
        const bool hit = wpa_missile_sweep(*this, *ctx.candidates, from, to, radius, objects,
                                           ignore, centre, normal, unit, ctx.scratch);
        int& reports = tl::core::wpa_r4_check_reports();
        if ((hit != old_hit || unit != old_unit || !wpa_same_vec(centre, old_centre) ||
             !wpa_same_vec(normal, old_normal)) &&
            reports < 8) {
            ++reports;
            TL_LOG_INFO("wpa r4 check: sweep %d/%d unit %lld/%lld centre (%g %g %g)/(%g %g %g)",
                        old_hit ? 1 : 0, hit ? 1 : 0, static_cast<long long>(old_unit),
                        static_cast<long long>(unit), static_cast<double>(old_centre.x),
                        static_cast<double>(old_centre.y), static_cast<double>(old_centre.z),
                        static_cast<double>(centre.x), static_cast<double>(centre.y),
                        static_cast<double>(centre.z));
            std::fprintf(stderr, "wpa r4 check: sweep %d/%d unit %lld/%lld\n", old_hit ? 1 : 0,
                         hit ? 1 : 0, static_cast<long long>(old_unit),
                         static_cast<long long>(unit));
        }
        return hit;
    };
    // make_missile_harm_hook(), reading the missile in hand; the collider memo dropped after
    // every blow (a unit may die, vanish, be made or change body).
    world.harm = [this, &ctx, &pools, &memo](int64_t unit, const tl::core::Vec3& push,
                                             float damage_scale, float soak) {
        const FlyingMissile& flying = *ctx.flying;
        memo.built = false;
        const bool landed =
            flying.level_placed || flying.detached
                ? level_missile_harm(flying.missile.spec, unit, ctx.struck_at, damage_scale, push)
            : flying.by_weapon
                ? (flying.source.caster_machine != nullptr
                       ? unit_weapon_missile_harm(flying.source.caster_machine,
                                                  flying.source.caster_node, unit, ctx.struck_at,
                                                  damage_scale, soak)
                       : weapon_missile_harm(unit, ctx.struck_at, damage_scale, soak))
                : missile_harm(flying.source, unit, soak, ctx.struck_at, damage_scale,
                               std::atan2(flying.missile.forward.x, flying.missile.forward.z));
        memo.built = false;
        if (landed) *ctx.candidates = pools.refresh(this, ctx.with_player);
        return landed;
    };
    world.get_active_units_at_position = [this, &ctx](const tl::core::Vec3& position, float radius,
                                                      std::vector<int64_t>* items_out) {
        const std::vector<tl::core::LevelScript::Reachable>& candidates = *ctx.candidates;
        std::vector<tl::core::ActiveUnitCandidate> active_candidates;
        active_candidates.reserve(candidates.size());
        for (const auto& c : candidates) {
            active_candidates.push_back({c.id, c.center});
        }
        std::vector<int64_t> hit = tl::core::get_active_units_at_position(
            active_candidates, position, radius, breakable_item_candidates(), items_out);
        TL_LOG_INFO("missile: '%s' area %.2f at (%.2f, %.2f, %.2f): %zu unit(s), %zu item(s)",
                    ctx.flying->missile.spec.name.c_str(), static_cast<double>(radius),
                    static_cast<double>(position.x), static_cast<double>(position.y),
                    static_cast<double>(position.z), hit.size(),
                    items_out != nullptr ? items_out->size() : size_t{0});
        return hit;
    };
    world.interact_item = [this](int64_t item) { return queue_item_interact(item); };
    world.unit_kind = [this](int64_t unit) {
        return standing_breakable(unit) != nullptr ? tl::core::MissileUnitKind::Item
                                                   : tl::core::MissileUnitKind::Character;
    };
    world.volatile_rolls = &tl::core::volatile_random();
    world.reflect = [this](int64_t unit) {
        return missile_reflect_share(unit == kMissilePlayer ? 0 : unit);
    };

    for (size_t i = 0; i < missiles.size();) {
        FlyingMissile& flying = missiles[i];
        const bool with_player = flying.level_placed || flying.source.caster_machine != nullptr;
        ctx.flying = &flying;
        ctx.with_player = with_player;
        ctx.candidates = &pools.take(this, with_player);

        const tl::core::Vec3 before = flying.missile.position;
        ctx.struck_at = ogre::Vector3(before.x, before.y, before.z);
        const tl::core::MissileStep step = tl::core::update_missile(flying.missile, delta, world);
        const tl::core::Vec3& p = flying.missile.position;
        const ogre::Vector3 now(p.x, p.y, p.z);
        if (flying.node != nullptr) {
            const tl::core::Vec3& f = flying.missile.forward;
            view_aim_node(flying.node, now, ogre::Vector3(f.x, f.y, f.z));
        }
        // Anything past the flight itself (particles placed, a skill event, nodes destroyed)
        // drops the collider memo.
        if (step.hit || step.killed || step.finished ||
            (!step.active_visible && !flying.active.empty())) {
            memo.built = false;
        }
        if (step.hit) {
            transient_particles.push_back(TransientParticles{
                place_particle_layout(flying.missile.spec.hit, now,
                                      flying.node != nullptr ? view_orientation(flying.node)
                                                             : ogre::Quaternion::IDENTITY,
                                      nullptr, ParticleStart::Cached),
                kMissileParticleStopSeconds, false, false, true});
        }
        if (step.killed) {
            TL_LOG_INFO("missile: %s ends at (%.2f, %.2f, %.2f) after %.2f units",
                        flying.missile.spec.name.c_str(), static_cast<double>(p.x),
                        static_cast<double>(p.y), static_cast<double>(p.z),
                        static_cast<double>(flying.missile.travelled_total));
            transient_particles.push_back(TransientParticles{
                place_particle_layout(flying.missile.spec.die, now, ogre::Quaternion::IDENTITY,
                                      nullptr, ParticleStart::Cached),
                kMissileParticleStopSeconds, false, false, true});
            constexpr int kMissileDie = 7;
            if (!flying.level_placed && !flying.by_weapon && !flying.detached &&
                flying.source.group != kMissileDie) {
                if (const tl::core::KnownSkill* skill = player_skill(flying.source.skill)) {
                    tl::core::SkillCastContext context = player_cast_context();
                    context.event_target = tl::core::SkillEventTarget{};
                    context.event_target.run = flying.source.run;
                    context.event_target.origin = p;
                    context.event_target.yaw =
                        flying.node != nullptr
                            ? view_orientation(flying.node).getYaw().valueRadians()
                            : 0.0f;
                    skill_runner_running(skill->entry.name)
                        .trigger_skill_event(*skill, kMissileDie, context);
                    pools.forget();
                }
            }
            memo.built = false;
        }
        if (!step.active_visible && !flying.active.empty()) destroy_particle_holders(flying.active);
        if (step.finished) {
            destroy_particle_holders(flying.active);
            if (flying.node != nullptr) view_destroy_node(flying.node);
            missiles.erase(missiles.begin() + static_cast<long>(i));
            continue;
        }
        ++i;
    }
    flush_item_interacts();
}
#endif

void World::step_missiles(float delta) {
#if defined(TL_PLATFORM_ARKOS)
    if (tl::core::wpa_r4_missiles()) {
        step_missiles_r4(delta);
        return;
    }
#endif
    dispose_transient_particles(delta);
    flush_item_interacts();
    if (missiles.empty()'''

edit("src/core/world_missiles.cpp",
     """void World::step_missiles(float delta) {
    dispose_transient_particles(delta);
    flush_item_interacts();
    if (missiles.empty()""",
     MISSILES_R4)

# ---------------------------------------------------------------- renderer_effects.cpp
edit("src/render/renderer_effects.cpp",
     '#if defined(TL_PLATFORM_ARKOS)\n#include "render/entity_tags.h"\n',
     '#if defined(TL_PLATFORM_ARKOS)\n#include "core/wpa_r4_switch.h"\n#include "render/entity_tags.h"\n\n#include <algorithm>\n#include <cstdio>\n')

edit("src/render/renderer_effects.cpp",
     """                                          std::vector<char>& drawn) {
    std::unordered_map<int64_t, size_t> wanted;
""",
     """                                          std::vector<char>& drawn) {
#if defined(TL_PLATFORM_ARKOS)
    // wpa r4 'sweeps': the entities from the memo step_missiles_r4() keeps (see world.h);
    // the same entity per index as the walk below, so the same sweeps.
    std::vector<const Ogre::Entity*> wpa_memo_entities;
    if (wpa_collider_memo.use) {
        WpaColliderMemo& memo = wpa_collider_memo;
        if (!memo.built) {
            memo.rows.clear();
            for (const auto& owner : spawned) {
                for (const SpawnedUnit& made : owner.second) {
                    if (made.entity == nullptr) continue;
                    memo.rows.push_back(WpaColliderMemo::Row{made.id, made.entity, 0});
                }
            }
            for (const auto& entry : scene_units) {
                if (entry.second.entity == nullptr) continue;
                memo.rows.push_back(WpaColliderMemo::Row{entry.second.node, entry.second.entity, 0});
            }
            // Spawned rows first, placed after: the last of an id is the last placed one, else
            // the last spawned one.
            std::stable_sort(memo.rows.begin(), memo.rows.end(),
                             [](const WpaColliderMemo::Row& a, const WpaColliderMemo::Row& b) {
                                 return a.id < b.id;
                             });
            size_t kept = 0;
            for (size_t r = 0; r < memo.rows.size(); ++r) {
                if (r + 1 < memo.rows.size() && memo.rows[r + 1].id == memo.rows[r].id) continue;
                memo.rows[kept++] = memo.rows[r];
            }
            memo.rows.resize(kept);
            memo.stamp = 0;
            memo.built = true;
        }
        if (++memo.stamp == 0) {
            for (WpaColliderMemo::Row& row : memo.rows) row.seen = 0;
            memo.stamp = 1;
        }
        const bool check = tl::core::wpa_r4_check();
        if (check) wpa_memo_entities.assign(ids.size(), nullptr);
        t.assign(ids.size(), 2.0f);
        drawn.assign(ids.size(), 0);
        for (size_t i = 0; i < ids.size(); ++i) {
            const auto at = std::lower_bound(
                memo.rows.begin(), memo.rows.end(), ids[i],
                [](const WpaColliderMemo::Row& row, int64_t id) { return row.id < id; });
            const Ogre::Entity* entity = nullptr;
            if (at != memo.rows.end() && at->id == ids[i] && at->seen != memo.stamp) {
                at->seen = memo.stamp;
                entity = at->entity;
            }
            if (check) {
                wpa_memo_entities[i] = entity;
                continue;
            }
            drawn[i] = unit_collider_sweep(entity, from, to, radius, t[i]) ? 1 : 0;
        }
        if (!check) return;
    }
#endif
    std::unordered_map<int64_t, size_t> wanted;
""")

edit("src/render/renderer_effects.cpp",
     """        const Ogre::Entity* entity = placed[i] != nullptr ? placed[i] : made_ones[i];
        drawn[i] = unit_collider_sweep(entity, from, to, radius, t[i]) ? 1 : 0;
""",
     """        const Ogre::Entity* entity = placed[i] != nullptr ? placed[i] : made_ones[i];
#if defined(TL_PLATFORM_ARKOS)
        if (!wpa_memo_entities.empty() && wpa_memo_entities[i] != entity) {
            int& reports = tl::core::wpa_r4_check_reports();
            if (reports < 8) {
                ++reports;
                TL_LOG_INFO("wpa r4 check: collider entity of %lld: memo %p, walk %p",
                            static_cast<long long>(ids[i]),
                            static_cast<const void*>(wpa_memo_entities[i]),
                            static_cast<const void*>(entity));
                std::fprintf(stderr, "wpa r4 check: collider entity of %lld differs\\n",
                             static_cast<long long>(ids[i]));
            }
        }
#endif
        drawn[i] = unit_collider_sweep(entity, from, to, radius, t[i]) ? 1 : 0;
""")
