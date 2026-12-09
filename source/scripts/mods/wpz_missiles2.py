"""wpa round 6 (RG353V): the missile step with identical results, cheaper.

r6broad:      Renderer::Impl::unit_collider_sweep answers (true, t = 2) without the frame
              transform, the collider's sort and its cast when the swept sphere's box cannot meet
              the collider's faces (a world-space ball test, exact: see the comment there).
r6breakables: wpa_missile_sweep's breakables (usable, with collision, their group bounds) listed
              once per step_missiles_r4 call; listed again after every harm hook, every item
              interact queued, every place round 4 drops its collider memo, and whenever
              w.breakables changes size.
r6pools:      the candidate pools gathered in place (no temporary, no copy), and after a landed
              blow gathered again only when next read (or before the next harm hook, whichever is
              first), which reads the same machine state the eager gather read.
TL_WPA_PROF=1: '  wpa r6: ...' every 150 step_missiles calls.  TL_WPA_CHECK=1: each cut also
              runs the upstream way and logs the first 8 differences.
Switch: core/wpa_r6_switch.h (arkos-wip/wpa). TL_WPA_OFF=r6 / r6broad,r6breakables,r6pools.
"""
from _modlib import edit

WM = "src/core/world_missiles.cpp"
RE = "src/render/renderer_effects.cpp"

# ================================================================ world_missiles.cpp
edit(WM,
     '#include "core/wpa_r4_switch.h"\n\n#include <cstdio>\n#include <cstring>\n#endif\n',
     '#include "core/wpa_r4_switch.h"\n#include "core/wpa_r6_switch.h"\n\n#include <cstdio>\n#include <cstring>\n#endif\n')

# The sweep's scratch: the breakables list (r6breakables).
edit(WM,
     r'''    std::vector<float> swept;
    std::vector<char> drawn;
};
''',
     r'''    std::vector<float> swept;
    std::vector<char> drawn;
    /// wpa r6 'breakables': the breakables the sweep's loop would not skip before its ignore
    /// test, with their group bounds, in w.breakables order; valid while `breakables_built`
    /// and w.breakables still has `breakables_size` entries. Used only when `use_breakables`.
    struct Breakable {
        int64_t id = 0;
        tl::core::Vec3 low;
        tl::core::Vec3 high;
    };
    bool use_breakables = false;
    bool breakables_built = false;
    size_t breakables_size = 0;
    std::vector<Breakable> breakables;
};

/// The sweep's breakable loop as upstream runs it.
void wpa_breakables_upstream(World& w, const tl::core::Vec3& from, const tl::core::Vec3& to,
                             float radius, const std::vector<int64_t>& ignore, float& best,
                             int64_t& unit) {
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
}

/// wpa r6 'breakables': the same loop over the list in `s` (group_bounds() is a pure lookup,
/// so asking it before the ignore test skips exactly the same entries).
void wpa_breakables_listed(World& w, WpaSweepScratch& s, const tl::core::Vec3& from,
                           const tl::core::Vec3& to, float radius,
                           const std::vector<int64_t>& ignore, float& best, int64_t& unit) {
    if (!s.breakables_built || s.breakables_size != w.breakables.size()) {
        s.breakables.clear();
        for (const World::BreakableWorld& b : w.breakables) {
            if (b.node == nullptr || !b.state.usable || !b.has_collision) continue;
            WpaSweepScratch::Breakable row;
            row.id = b.id;
            if (!w.collision.group_bounds(b.id, row.low, row.high)) continue;
            s.breakables.push_back(row);
        }
        s.breakables_size = w.breakables.size();
        s.breakables_built = true;
    }
    for (const WpaSweepScratch::Breakable& b : s.breakables) {
        if (std::find(ignore.begin(), ignore.end(), b.id) != ignore.end()) continue;
        const float t = box_sweep_t(from, to, radius, b.low, b.high);
        if (t < best) {
            best = t;
            unit = b.id;
        }
    }
}
''')

edit(WM,
     r'''    w.unit_collider_sweeps(ids, from, to, radius, swept, drawn);
    for (size_t k = 0; k < met.size(); ++k) {''',
     r'''    const bool wpa_prof = tl::core::wpa_r6_prof();
    {
        const tl::core::WpaR6Span span(wpa_prof, tl::core::WpaR6Prof::kUnits);
        w.unit_collider_sweeps(ids, from, to, radius, swept, drawn);
    }
    for (size_t k = 0; k < met.size(); ++k) {''')

edit(WM,
     r'''    for (const World::BreakableWorld& b : w.breakables) {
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
        if (w.collision.pre_sorted_sphere_collision(from, to, radius, objects, hit)) {''',
     r'''    {
        const tl::core::WpaR6Span span(wpa_prof, tl::core::WpaR6Prof::kBreakables);
        if (s.use_breakables) {
            const float best_before = best;
            const int64_t unit_before = unit;
            wpa_breakables_listed(w, s, from, to, radius, ignore, best, unit);
            if (tl::core::wpa_r6_check()) {
                float old_best = best_before;
                int64_t old_unit = unit_before;
                wpa_breakables_upstream(w, from, to, radius, ignore, old_best, old_unit);
                int& reports = tl::core::wpa_r6_check_reports();
                if ((std::memcmp(&old_best, &best, sizeof(float)) != 0 || old_unit != unit) &&
                    reports < 8) {
                    ++reports;
                    TL_LOG_INFO("wpa r6 check: breakables best %g/%g unit %lld/%lld",
                                static_cast<double>(old_best), static_cast<double>(best),
                                static_cast<long long>(old_unit), static_cast<long long>(unit));
                    std::fprintf(stderr, "wpa r6 check: breakables best %g/%g unit %lld/%lld\n",
                                 static_cast<double>(old_best), static_cast<double>(best),
                                 static_cast<long long>(old_unit), static_cast<long long>(unit));
                }
            }
        } else {
            wpa_breakables_upstream(w, from, to, radius, ignore, best, unit);
        }
    }
    if (!w.collision.empty()) {
        {
            const tl::core::WpaR6Span span(wpa_prof, tl::core::WpaR6Prof::kLevelSort);
            w.collision.sort_for_collision_by_points(from, to, radius);
        }
        tl::core::CollisionHit hit;
        bool wpa_level_hit = false;
        {
            const tl::core::WpaR6Span span(wpa_prof, tl::core::WpaR6Prof::kLevelCast);
            wpa_level_hit = w.collision.pre_sorted_sphere_collision(from, to, radius, objects, hit);
        }
        if (wpa_level_hit) {''')

# In-place gathers and the pool comparison (r6pools), beside wpa_same_vec.
edit(WM,
     r'''bool wpa_same_vec(const tl::core::Vec3& a, const tl::core::Vec3& b) {''',
     r'''/// wpa r6 'pools': gather_missile_candidates() into `pool` itself, the same elements in the
/// same order (machines in level_machines order, the player last under the same test).
template <typename ImplT>
void wpa_gather_in_place(const ImplT* impl, bool level_placed,
                         std::vector<tl::core::LevelScript::Reachable>& pool) {
    const tl::core::WpaR6Span span(tl::core::wpa_r6_prof(), tl::core::WpaR6Prof::kGather);
    pool.clear();
    for (const tl::core::LevelScript* machine : impl->level_machines) {
        machine->reachable_characters(pool);
    }
    if (level_placed && !impl->player_health.dead && impl->subject_node != nullptr) {
        const float body = impl->player_stats.radius > 0.0f ? impl->player_stats.radius
                                                            : tl::core::kDefaultCollisionRadius;
        const ogre::Vector3 feet = impl->view_position(impl->subject_node);
        tl::core::LevelScript::Reachable you;
        you.id = kMissilePlayer;
        you.unit = "the player";
        you.center = {feet.x, feet.y + body, feet.z};
        you.radius = body;
        you.alignment = tl::core::UnitStats::Alignment::Friendly;
        pool.push_back(you);
    }
    if (tl::core::wpa_r6_prof()) tl::core::wpa_r6_prof_data().units += pool.size();
}

/// Whether two pools hold the same elements, bit for bit.
bool wpa_same_pool(const std::vector<tl::core::LevelScript::Reachable>& a,
                   const std::vector<tl::core::LevelScript::Reachable>& b) {
    if (a.size() != b.size()) return false;
    for (size_t i = 0; i < a.size(); ++i) {
        const tl::core::LevelScript::Reachable& x = a[i];
        const tl::core::LevelScript::Reachable& y = b[i];
        if (x.id != y.id || x.unit != y.unit || x.alignment != y.alignment ||
            x.mimic_idle != y.mimic_idle ||
            std::memcmp(&x.radius, &y.radius, sizeof(float)) != 0 ||
            std::memcmp(&x.center.x, &y.center.x, sizeof(float)) != 0 ||
            std::memcmp(&x.center.y, &y.center.y, sizeof(float)) != 0 ||
            std::memcmp(&x.center.z, &y.center.z, sizeof(float)) != 0) {
            return false;
        }
    }
    return true;
}

bool wpa_same_vec(const tl::core::Vec3& a, const tl::core::Vec3& b) {''')

# The step: profile scope, and the dispose/flush timed.
edit(WM,
     r'''void World::step_missiles_r4(float delta) {
    dispose_transient_particles(delta);
    flush_item_interacts();
''',
     r'''void World::step_missiles_r4(float delta) {
    // wpa r6: TL_WPA_PROF's whole-call time and its line every 150 calls.
    struct WpaR6Call {
        const bool on = tl::core::wpa_r6_prof();
        const int64_t start = on ? tl::core::wpa_r6_now() : 0;
        WpaR6Call() = default;
        ~WpaR6Call() {
            if (!on) return;
            tl::core::wpa_r6_prof_add(tl::core::WpaR6Prof::kStep, start);
            tl::core::wpa_r6_prof_line();
        }
        WpaR6Call(const WpaR6Call&) = delete;
        WpaR6Call& operator=(const WpaR6Call&) = delete;
    } wpa_r6_call;
    const bool r6prof = wpa_r6_call.on;
    {
        const tl::core::WpaR6Span span(r6prof, tl::core::WpaR6Prof::kDispose);
        dispose_transient_particles(delta);
        flush_item_interacts();
    }
    if (r6prof) tl::core::wpa_r6_prof_data().missiles += missiles.size();
''')

# Context: the lazy pools, their CHECK shadows; the read accessor.
edit(WM,
     r'''        bool with_player = false;
        WpaSweepScratch scratch;
    } ctx;
''',
     r'''        bool with_player = false;
        WpaSweepScratch scratch;
        /// wpa r6 'pools': pools[k] is behind a landed blow and is gathered again before it is
        /// next read or before the next harm hook runs (whichever comes first).
        bool dirty[2] = {false, false};
        /// TL_WPA_CHECK: what upstream's eagerly gathered pools[k] would hold.
        std::vector<tl::core::LevelScript::Reachable> shadow[2];
        bool shadow_ok[2] = {false, false};
    } ctx;
    const bool r6pools = tl::core::wpa_r6_pools();
    const bool r6check = tl::core::wpa_r6_check();
    ctx.scratch.use_breakables = tl::core::wpa_r6_breakables();
    ctx.scratch.breakables_built = false;
    // r6pools: a dirty pool gathered now. Between a landed blow and this point only
    // missile.cpp's own code and hooks that change no machine state (sweep, unit, closest,
    // active units, unit_kind, reflect, interact_item's queue, the volatile rolls) or the step
    // loop's drawing calls ran: harm flushes first, and the skill event is followed by
    // pools.forget() (a pool not pooled is gathered at its take and its flag cleared there).
    auto wpa_flush = [this, &ctx, &pools](int kind) {
        if (!ctx.dirty[kind]) return;
        ctx.dirty[kind] = false;
        if (!pools.pooled[kind]) return;
        wpa_gather_in_place(this, kind == 1, pools.pools[kind]);
    };
    // What the hooks read through ctx.candidates.
    auto wpa_pool = [&ctx, &wpa_flush, r6pools,
                     r6check]() -> std::vector<tl::core::LevelScript::Reachable>& {
        if (!r6pools) return *ctx.candidates;
        const int kind = ctx.with_player ? 1 : 0;
        wpa_flush(kind);
        if (r6check && ctx.shadow_ok[kind] && !wpa_same_pool(*ctx.candidates, ctx.shadow[kind])) {
            int& reports = tl::core::wpa_r6_check_reports();
            if (reports < 8) {
                ++reports;
                TL_LOG_INFO("wpa r6 check: pool %d differs: %zu lazy, %zu eager", kind,
                            ctx.candidates->size(), ctx.shadow[kind].size());
                std::fprintf(stderr, "wpa r6 check: pool %d differs: %zu lazy, %zu eager\n", kind,
                             ctx.candidates->size(), ctx.shadow[kind].size());
            }
        }
        return *ctx.candidates;
    };
''')

edit(WM,
     r'''    world.unit = [&ctx](int64_t id, tl::core::Vec3& c, float& r, bool& alive) {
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
''',
     r'''    world.unit = [&wpa_pool](int64_t id, tl::core::Vec3& c, float& r, bool& alive) {
        return missile_unit(wpa_pool(), id, c, r, alive);
    };
    world.closest_target = [&wpa_pool](const tl::core::Vec3& at, const tl::core::Vec3& fwd,
                                       float angle, float sight) {
        return missile_closest(wpa_pool(), at, fwd, angle, sight);
    };
    world.sweep = [this, &ctx, &memo, &wpa_pool, r6prof](
                      const tl::core::Vec3& from, const tl::core::Vec3& to, float radius,
                      bool objects, const std::vector<int64_t>& ignore, tl::core::Vec3& centre,
                      tl::core::Vec3& normal, int64_t& unit) {
        wpa_pool();  // r6pools: *ctx.candidates current before either sweep reads it
        const tl::core::WpaR6Span span(r6prof, tl::core::WpaR6Prof::kSweep);
''')

# The harm hook: flush both pools first, invalidate the breakables list, lazy regather.
edit(WM,
     r'''    world.harm = [this, &ctx, &pools, &memo](int64_t unit, const tl::core::Vec3& push,
                                             float damage_scale, float soak) {
        const FlyingMissile& flying = *ctx.flying;
        memo.built = false;
''',
     r'''    world.harm = [this, &ctx, &pools, &memo, &wpa_flush, r6pools, r6check, r6prof](
                     int64_t unit, const tl::core::Vec3& push, float damage_scale, float soak) {
        // r6pools: both pools as upstream's eager gathers saw them, before this blow can
        // change anything (a blow that does not land may still change a machine).
        if (r6pools) {
            wpa_flush(0);
            wpa_flush(1);
        }
        const FlyingMissile& flying = *ctx.flying;
        const int64_t wpa_harm_start = r6prof ? tl::core::wpa_r6_now() : 0;
        ctx.scratch.breakables_built = false;
        memo.built = false;
''')

edit(WM,
     r'''        memo.built = false;
        if (landed) *ctx.candidates = pools.refresh(this, ctx.with_player);
        return landed;
''',
     r'''        memo.built = false;
        ctx.scratch.breakables_built = false;
        if (r6prof) tl::core::wpa_r6_prof_add(tl::core::WpaR6Prof::kHarm, wpa_harm_start);
        if (landed) {
            if (r6pools) {
                // MissilePools::refresh(): the other kind is gathered when next taken; this
                // kind when next read (wpa_flush).
                const int kind = ctx.with_player ? 1 : 0;
                pools.pooled[1 - kind] = false;
                ctx.dirty[kind] = true;
                if (r6check) {
                    ctx.shadow[kind] = gather_missile_candidates(this, ctx.with_player);
                    ctx.shadow_ok[kind] = true;
                }
            } else {
                const tl::core::WpaR6Span span(r6prof, tl::core::WpaR6Prof::kGather);
                *ctx.candidates = pools.refresh(this, ctx.with_player);
                if (r6prof) tl::core::wpa_r6_prof_data().units += ctx.candidates->size();
            }
        }
        return landed;
''')

edit(WM,
     r'''    world.get_active_units_at_position = [this, &ctx](const tl::core::Vec3& position, float radius,
                                                      std::vector<int64_t>* items_out) {
        const std::vector<tl::core::LevelScript::Reachable>& candidates = *ctx.candidates;
''',
     r'''    world.get_active_units_at_position = [this, &ctx, &wpa_pool](const tl::core::Vec3& position,
                                                                 float radius,
                                                                 std::vector<int64_t>* items_out) {
        const std::vector<tl::core::LevelScript::Reachable>& candidates = wpa_pool();
''')

edit(WM,
     r'''        return hit;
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

    for (size_t i = 0; i < missiles.size();) {''',
     r'''        return hit;
    };
    // r6breakables: a queued interact breaks nothing until flush_item_interacts(), but the list
    // is dropped here too.
    world.interact_item = [this, &ctx](int64_t item) {
        ctx.scratch.breakables_built = false;
        return queue_item_interact(item);
    };
    world.unit_kind = [this](int64_t unit) {
        return standing_breakable(unit) != nullptr ? tl::core::MissileUnitKind::Item
                                                   : tl::core::MissileUnitKind::Character;
    };
    world.volatile_rolls = &tl::core::volatile_random();
    world.reflect = [this](int64_t unit) {
        return missile_reflect_share(unit == kMissilePlayer ? 0 : unit);
    };

    for (size_t i = 0; i < missiles.size();) {''')

edit(WM,
     r'''        ctx.candidates = &pools.take(this, with_player);
''',
     r'''        if (r6pools) {
            // MissilePools::take(), gathered in place; a pool gathered here is current.
            const int kind = with_player ? 1 : 0;
            if (!pools.pooled[kind]) {
                wpa_gather_in_place(this, with_player, pools.pools[kind]);
                pools.pooled[kind] = true;
                ctx.dirty[kind] = false;
                if (r6check) {
                    ctx.shadow[kind] = pools.pools[kind];
                    ctx.shadow_ok[kind] = true;
                }
            }
            ctx.candidates = &pools.pools[kind];
        } else {
            const bool wpa_gathers = r6prof && !pools.pooled[with_player ? 1 : 0];
            {
                const tl::core::WpaR6Span span(wpa_gathers, tl::core::WpaR6Prof::kGather);
                ctx.candidates = &pools.take(this, ctx.with_player);
            }
            if (wpa_gathers) tl::core::wpa_r6_prof_data().units += ctx.candidates->size();
        }
''')

edit(WM,
     r'''        if (flying.node != nullptr) {
            const tl::core::Vec3& f = flying.missile.forward;
            view_aim_node(flying.node, now, ogre::Vector3(f.x, f.y, f.z));
        }
        // Anything past the flight itself (particles placed, a skill event, nodes destroyed)
        // drops the collider memo.
        if (step.hit || step.killed || step.finished ||
            (!step.active_visible && !flying.active.empty())) {
            memo.built = false;
        }
''',
     r'''        if (flying.node != nullptr) {
            const tl::core::WpaR6Span span(r6prof, tl::core::WpaR6Prof::kAim);
            const tl::core::Vec3& f = flying.missile.forward;
            view_aim_node(flying.node, now, ogre::Vector3(f.x, f.y, f.z));
        }
        // Anything past the flight itself (particles placed, a skill event, nodes destroyed)
        // drops the collider memo.
        if (step.hit || step.killed || step.finished ||
            (!step.active_visible && !flying.active.empty())) {
            memo.built = false;
            ctx.scratch.breakables_built = false;
        }
        const int64_t wpa_layouts_start = r6prof ? tl::core::wpa_r6_now() : 0;
''')

edit(WM,
     r'''                    pools.forget();
                }
            }
            memo.built = false;
        }
        if (!step.active_visible && !flying.active.empty()) destroy_particle_holders(flying.active);
        if (step.finished) {
            destroy_particle_holders(flying.active);
            if (flying.node != nullptr) view_destroy_node(flying.node);
''',
     r'''                    pools.forget();
                }
            }
            memo.built = false;
            ctx.scratch.breakables_built = false;
        }
        if (r6prof) {
            // hit/die layouts placed, with the die branch's skill event
            tl::core::WpaR6Prof& prof = tl::core::wpa_r6_prof_data();
            prof.ns[tl::core::WpaR6Prof::kLayouts] += tl::core::wpa_r6_now() - wpa_layouts_start;
            prof.n[tl::core::WpaR6Prof::kLayouts] += (step.hit ? 1u : 0u) + (step.killed ? 1u : 0u);
        }
        if (!step.active_visible && !flying.active.empty()) {
            const tl::core::WpaR6Span span(r6prof, tl::core::WpaR6Prof::kDestroy);
            destroy_particle_holders(flying.active);
        }
        if (step.finished) {
            {
                const tl::core::WpaR6Span span(r6prof, tl::core::WpaR6Prof::kDestroy);
                destroy_particle_holders(flying.active);
                if (flying.node != nullptr) view_destroy_node(flying.node);
            }
''')

# ================================================================ renderer_effects.cpp
edit(RE,
     '#include "core/wpa_r4_switch.h"\n#include "render/entity_tags.h"\n',
     '#include "core/wpa_r4_switch.h"\n#include "core/wpa_r6_switch.h"\n#include "render/entity_tags.h"\n\n#include <cmath>\n')

edit(RE,
     r'''// `CBaseUnit::sphereCollision(start, end, radius, ...)`.
bool Renderer::Impl::unit_collider_sweep(''',
     r'''#if defined(TL_PLATFORM_ARKOS)
namespace {

/// wpa r6 'broad': whether a sphere of `radius` swept from `from` to `to` certainly meets none
/// of `collider`'s faces in the frame of `node` (its derived position and orientation, no
/// scale, as unit_collider_sweep() turns the ends). unit_collider_sweep's answer is then
/// (true, t = 2): may_sort_any(), list_sphere()'s list test and every face's test all first
/// require the face (or list) bounds to meet the sweep box, the AABB of the two turned ends
/// grown by `radius`.
///  - That box lies in the ball about the turned midpoint of radius |d|/2 + radius*sqrt(3)
///    (half-extents |d_i|/2 + radius; Minkowski), grown by sqrt(3)*e where e bounds how far a
///    turned end is from a rigid turn: Ogre's q*v with q = inverse of a quaternion of squared
///    norm n gives (1-1/n)v + (1/n)Rv, off Rv by at most 2|1-1/n||v|.
///  - Every face lies in the collider's bounds, so in the ball about the origin of radius
///    reach = the largest corner norm of bounds().
///  - A rigid turn keeps distances: the turned midpoint is |m - at| from the origin.
/// So |m - at| > |d|/2 + radius*sqrt(3) + reach + sqrt(3)e + margin means the two balls, and
/// so the box and every face bounds, are apart. The margin covers float rounding. Anything odd
/// (negative radius, NaN, a quaternion far from unit) answers false: the full sweep runs.
bool wpa_r6_far(const tl::core::CollisionWorld& collider, const Ogre::SceneNode* node,
                const tl::core::Vec3& from, const tl::core::Vec3& to, float radius) {
    static const tl::core::CollisionWorld* owner = nullptr;
    static size_t faces = 0;
    static float reach = -1.0f;
    if (owner != &collider || faces != collider.triangle_count()) {
        owner = &collider;
        faces = collider.triangle_count();
        reach = -1.0f;
        tl::core::Vec3 low;
        tl::core::Vec3 high;
        if (collider.bounds(low, high)) {
            const float x = std::max(low.x * low.x, high.x * high.x);
            const float y = std::max(low.y * low.y, high.y * high.y);
            const float z = std::max(low.z * low.z, high.z * high.z);
            const float r = std::sqrt(x + y + z);
            if (std::isfinite(r)) reach = r * 1.0001f + 1e-4f;
        }
    }
    if (!(reach >= 0.0f) || !(radius >= 0.0f) || !std::isfinite(radius)) return false;
    const Ogre::Quaternion& q = node->_getDerivedOrientation();
    const float n = q.w * q.w + q.x * q.x + q.y * q.y + q.z * q.z;
    if (!(n > 0.98f && n < 1.02f)) return false;
    const Ogre::Vector3& at = node->_getDerivedPosition();
    const float mx = (from.x + to.x) * 0.5f - at.x;
    const float my = (from.y + to.y) * 0.5f - at.y;
    const float mz = (from.z + to.z) * 0.5f - at.z;
    const float dx = to.x - from.x;
    const float dy = to.y - from.y;
    const float dz = to.z - from.z;
    const float dist = std::sqrt(mx * mx + my * my + mz * mz);
    const float half = 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!std::isfinite(dist) || !std::isfinite(half)) return false;
    const float ends = dist + half;  // bounds |from - at| and |to - at|
    const float bent = 2.0f * std::fabs(1.0f - 1.0f / n) * ends * 1.7321f * 1.01f;
    const float margin = 1e-3f + 1e-4f * (ends + radius + reach) + bent;
    return dist > half + radius * 1.7321f + reach + margin;
}

/// TL_WPA_CHECK: set while the upstream body runs for a rejected sweep.
bool wpa_r6_checking = false;

}  // namespace
#endif

// `CBaseUnit::sphereCollision(start, end, radius, ...)`.
bool Renderer::Impl::unit_collider_sweep(''')

edit(RE,
     r'''    if (unit_collider.empty()) return false;

    // The unit's bounds first; then both ends into the unit's frame: less its
''',
     r'''    if (unit_collider.empty()) return false;
#if defined(TL_PLATFORM_ARKOS)
    // wpa r6 'broad': (true, t = 2) when the sweep cannot reach the collider (wpa_r6_far).
    if (tl::core::wpa_r6_prof()) ++tl::core::wpa_r6_prof_data().collider;
    if (tl::core::wpa_r6_broad() && !wpa_r6_checking &&
        wpa_r6_far(unit_collider, entity->getParentSceneNode(), from, to, radius)) {
        if (tl::core::wpa_r6_prof()) ++tl::core::wpa_r6_prof_data().rejected;
        if (tl::core::wpa_r6_check()) {
            wpa_r6_checking = true;
            float upstream_t = 2.0f;
            const bool upstream = unit_collider_sweep(entity, from, to, radius, upstream_t);
            wpa_r6_checking = false;
            int& reports = tl::core::wpa_r6_check_reports();
            if ((!upstream || upstream_t != 2.0f) && reports < 8) {
                ++reports;
                TL_LOG_INFO("wpa r6 check: broad phase rejected a sweep upstream answers %d, t %g",
                            upstream ? 1 : 0, static_cast<double>(upstream_t));
                std::fprintf(stderr,
                             "wpa r6 check: broad phase rejected a sweep upstream answers %d, t %g\n",
                             upstream ? 1 : 0, static_cast<double>(upstream_t));
            }
        }
        t = 2.0f;
        return true;
    }
#endif

    // The unit's bounds first; then both ends into the unit's frame: less its
''')
