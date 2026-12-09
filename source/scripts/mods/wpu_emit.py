"""wpb round 5 (ArkOS speed, part `r5emit`): a RUNTIME multiplier on ParticleUniverse emission that
follows the frame-budget governor (core/wpd_r4_governor.h, tl::core::wpd_r4_level()). While a fight
pile-up has the governor engaged, emitters release fewer NEW particles: level 1 x0.75, level 2 x0.55,
level 3 x0.40 of today's rate (TL_WPB_SCALE1..3), on top of round 1's `particles=`. Particles already
alive live out their life, visual quotas are untouched, so nothing pops or vanishes. Level 0 (town,
calm scenes, menus): nothing is touched (an emitter's rate is only ever rebuilt after an engagement,
and then from today's exact array).

How: when a system is built (build_torchlight_particle), each eligible emitter's emission-rate array
as today's code made it (the node's, or the constructor's 15/s, after round 1's `particles=` scaling)
is kept in a registry keyed by the system (and its unique name). When the governor's level changes
(checked once per frame in ParticleUniverseHost::set_game_paused, which Renderer::Impl::advance calls
every frame outside ParticleUniverse's update), every live system of every scene manager is walked
once and each kept emitter gets setDynEmissionRate(dynamic_from_array(array x scale)). Systems built
while engaged take the current scale at once. mRemainder / force-emission state are not touched by
setDynEmissionRate. Registry entries are only looked up from live scene-manager lists (never
dereferenced otherwise), dropped by destroy_torchlight_particle, overwritten when an address comes
back, and pruned when stale ones pile up.

Exempt (rate never touched): techniques that feed the light map (IS LIGHT), NO CULLING techniques,
Line emitters (beams: their count comes from the line, not the rate), emitters with no scalable
value. Bursts (emit duration 0 at both ends = force emission of the whole rate at once): a count,
cut with round 1's handheld_count() rule (2 or fewer kept, never below 2). Continuous emitters: at
most cut down to 2 particles per emit-duration cycle (one of 2 or fewer per cycle is exempt), so a
hit flash or ground decal never disappears. Emit-over-distance emitters (trails): never below x0.75.

Switch: TL_WPB_OFF unset = on; 1/all/r5/r5emit = off (today's code: nothing registered, nothing
rescaled). TL_WPB_LOG=1: one log line per level change (emitters rescaled, the walk's microseconds).
Force a level for tests with the governor's TL_WPD_GOV=0..3."""
from _modlib import edit

PW = "src/render/particle_wrappers.cpp"
PH = "src/render/particle_wrappers.h"
PU = "src/render/particle_universe.cpp"

# --- particle_wrappers.cpp: includes ---------------------------------------------------------------
edit(PW, """#include <OgreTimer.h>

#include "render/unit_opacity.h"
#endif
""", """#include <OgreTimer.h>

#include "render/unit_opacity.h"

#include <chrono>

#include "core/wpb_r5_switch.h"
#include "core/wpd_r4_governor.h"
#endif
""")

# --- particle_wrappers.cpp: the registry, capture and rescale (anonymous namespace) ------------------
edit(PW, """    for (const size_t slot : dynamic_value_slots(rate)) {
        rate[slot] = burst ? handheld_count(rate[slot], factor) : rate[slot] * factor;
    }
    wrapper.emitter->setDynEmissionRate(dynamic_from_array(rate));
}
#endif
""", """    for (const size_t slot : dynamic_value_slots(rate)) {
        rate[slot] = burst ? handheld_count(rate[slot], factor) : rate[slot] * factor;
    }
    wrapper.emitter->setDynEmissionRate(dynamic_from_array(rate));
}

/// PORT (ArkOS speed, wpb r5emit): one emitter whose emission rate follows the governor's level.
struct WpbEmitRecord {
    PU::ParticleEmitter* emitter = nullptr;
    /// The rate array today's code built the emitter's attribute from (after `particles=`).
    std::vector<float> rate;
    /// A force emission (the whole rate at once): its values are counts.
    bool burst = false;
    /// The lowest multiplier this emitter takes (continuous: 2 particles a cycle; trails 0.75).
    float floor = 0.0f;
    /// The multiplier its attribute holds now (1 = today's).
    float applied = 1.0f;
};

/// The kept emitters of one system built by the wrapper, with its (unique) name: looked up only
/// with a live system from a scene manager's list, and only used when the name still matches.
struct WpbSystemEntry {
    std::string name;
    std::vector<WpbEmitRecord> emitters;
};

std::unordered_map<const PU::ParticleSystem*, WpbSystemEntry>& wpb_entries() {
    static std::unordered_map<const PU::ParticleSystem*, WpbSystemEntry> entries;
    return entries;
}

/// The multiplier in force (1 at level 0): what a system built now starts with.
float& wpb_scale_now() {
    static float scale = 1.0f;
    return scale;
}

/// The record's attribute made again for `scale` (bounded by its floor). False when it already
/// holds that. At 1 it is rebuilt from today's exact array: the same values as before engaging.
bool wpb_apply(WpbEmitRecord& record, float scale) {
    const float wanted = scale >= 1.0f ? 1.0f : std::max(scale, record.floor);
    if (wanted == record.applied) return false;
    std::vector<float> values = record.rate;
    if (wanted < 1.0f) {
        for (const size_t slot : dynamic_value_slots(values)) {
            values[slot] =
                record.burst ? handheld_count(values[slot], wanted) : values[slot] * wanted;
        }
    }
    record.emitter->setDynEmissionRate(dynamic_from_array(values));
    record.applied = wanted;
    return true;
}

/// Once the emitter's node is read (round 1 has scaled it already): keep what rebuilds its rate,
/// unless it is exempt. Not a single attribute is read (a random one would draw from `rand()`).
void wpb_capture_emitter(const EmitterWrapper& wrapper, const CmpNode& node,
                         std::vector<WpbEmitRecord>& out) {
    if (!tl::core::wpb_r5_emit()) return;
    if (wrapper.emitter == nullptr || wrapper.parent == nullptr ||
        wrapper.parent->technique == nullptr) {
        return;
    }
    if (wrapper.parent->is_light || wrapper.parent->technique->isNoCull()) return;
    if (wrapper.type == kEmitterLine) return;
    namespace f = cmp_field::emitter;
    std::vector<float> rate =
        node.field(f::kEmitRate) ? read_floats(node, f::kEmitRate) : std::vector<float>{0.0f, 15.0f};
    const std::vector<float> duration = node.field(f::kEmitDuration)
                                            ? read_floats(node, f::kEmitDuration)
                                            : std::vector<float>{0.0f, 1.0f};
    const std::vector<size_t> rate_slots = dynamic_value_slots(rate);
    if (rate_slots.empty()) return;
    const std::vector<size_t> duration_slots = dynamic_value_slots(duration);
    // Round 1's burst (every duration value 0) and today's array exactly as it built it.
    bool all_zero = true;
    for (const size_t slot : duration_slots) {
        if (duration[slot] != 0.0f) all_zero = false;
    }
    const float factor = handheld_particles();
    if (factor < 1.0f) {
        for (const size_t slot : rate_slots) {
            rate[slot] = all_zero ? handheld_count(rate[slot], factor) : rate[slot] * factor;
        }
    }
    // The library's force emission is a duration of 0 at both ends: the first and the last
    // control point's values (a broader test than round 1's, so more is treated as a count).
    bool ends_zero = !duration_slots.empty();
    // Values per control point: random (min, max) and random curves 2, a fixed value and curves 1.
    const int duration_kind = duration.empty() ? 0 : static_cast<int>(duration[0]);
    const size_t per_point =
        (duration_kind == 1 || duration_kind == 4 || duration_kind == 5) ? 2 : 1;
    for (size_t i = 0; i < duration_slots.size(); ++i) {
        const bool end = i < per_point || i + per_point >= duration_slots.size();
        if (end && duration[duration_slots[i]] != 0.0f) ends_zero = false;
    }
    WpbEmitRecord record;
    record.emitter = wrapper.emitter;
    record.burst = all_zero || ends_zero;
    float most = 0.0f;
    for (const size_t slot : rate_slots) most = std::max(most, rate[slot]);
    if (!(most > 0.0f)) return;
    if (record.burst) {
        if (!(most > 2.0f)) return;  // handheld_count() keeps every value of 2 or fewer
        record.floor = 0.0f;         // handheld_count() never brings a count below 2
    } else if (wrapper.emitter->isEmitOverDistance()) {
        record.floor = 0.75f;  // trails: one particle per 1/rate units; at most a quarter fewer
    } else {
        float shortest = duration_slots.empty() ? 1.0f : duration[duration_slots[0]];
        for (const size_t slot : duration_slots) shortest = std::min(shortest, duration[slot]);
        const float per_cycle = most * shortest;
        if (!(per_cycle > 2.0f)) return;  // 2 or fewer a cycle: kept as it is
        record.floor = std::min(1.0f, 2.0f / per_cycle);
    }
    if (!(record.floor < 1.0f)) return;
    record.rate = std::move(rate);
    if (wpb_scale_now() < 1.0f) wpb_apply(record, wpb_scale_now());
    out.push_back(std::move(record));
}

/// Drops entries whose system is no longer in any scene manager's list (never dereferenced).
void wpb_prune() {
    auto& entries = wpb_entries();
    Ogre::Root* root = Ogre::Root::getSingletonPtr();
    if (root == nullptr) return;
    std::unordered_map<const PU::ParticleSystem*, WpbSystemEntry> kept;
    for (const auto& [scene_name, scene] : root->getSceneManagers()) {
        (void)scene_name;
        for (const auto& [name, object] :
             scene->getMovableObjects(PU::ParticleSystemFactory::PU_FACTORY_TYPE_NAME)) {
            (void)name;
            const auto found = entries.find(static_cast<PU::ParticleSystem*>(object));
            if (found != entries.end()) kept.emplace(found->first, std::move(found->second));
        }
    }
    entries.swap(kept);
}

/// A system just built: its kept emitters, under its address (an old entry there is replaced).
void wpb_register_system(const TorchlightParticle& out, std::vector<WpbEmitRecord>&& records) {
    if (out.system == nullptr || !tl::core::wpb_r5_emit()) return;
    auto& entries = wpb_entries();
    if (records.empty()) {
        entries.erase(out.system);
        return;
    }
    WpbSystemEntry& entry = entries[out.system];
    entry.name = out.system->getName();
    entry.emitters = std::move(records);
    static size_t prune_at = 2048;
    if (entries.size() > prune_at) {
        wpb_prune();
        prune_at = std::max<size_t>(2048, entries.size() * 2);
    }
}

void wpb_forget_system(const PU::ParticleSystem* system) {
    if (!tl::core::wpb_r5_emit()) return;
    wpb_entries().erase(system);
}
#endif
""")

# --- particle_wrappers.cpp: keep each emitter's rate as the system is built --------------------------
edit(PW, """    std::vector<EmitterWrapper> emitters;
    emitters.reserve(parts.size());
    for (const CmpNode* part : parts) {
        if (part->type == cmp_type::kEmitter) {
            emitters.emplace_back();
            construct_emitter(emitters.back(), tech);
            read_emitter(emitters.back(), *part);
""", """    std::vector<EmitterWrapper> emitters;
    emitters.reserve(parts.size());
#if defined(TL_PLATFORM_ARKOS)
    std::vector<WpbEmitRecord> wpb_records;
#endif
    for (const CmpNode* part : parts) {
        if (part->type == cmp_type::kEmitter) {
            emitters.emplace_back();
            construct_emitter(emitters.back(), tech);
            read_emitter(emitters.back(), *part);
#if defined(TL_PLATFORM_ARKOS)
            wpb_capture_emitter(emitters.back(), *part, wpb_records);
#endif
""")

edit(PW, """#if defined(TL_PLATFORM_ARKOS)
    register_idle_candidate(context, out);
#endif
    return true;
}
""", """#if defined(TL_PLATFORM_ARKOS)
    register_idle_candidate(context, out);
    wpb_register_system(out, std::move(wpb_records));
#endif
    return true;
}
""")

# --- particle_wrappers.cpp: the level-change walk ---------------------------------------------------
edit(PW, """void start_torchlight_particle(TorchlightParticle& particle) {
    if (particle.system == nullptr) return;
""", """#if defined(TL_PLATFORM_ARKOS)
void wpb_poll_emission_scale() {
    if (!tl::core::wpb_r5_emit()) return;
    static int known_level = 0;
    const int level = tl::core::wpd_r4_level();
    if (level == known_level) return;
    known_level = level;
    const float scale = tl::core::wpb_r5_scale(level);
    if (scale == wpb_scale_now()) return;
    wpb_scale_now() = scale;
    auto& entries = wpb_entries();
    Ogre::Root* root = Ogre::Root::getSingletonPtr();
    if (entries.empty() || root == nullptr) return;
    const auto began = std::chrono::steady_clock::now();
    size_t rescaled = 0;
    size_t systems = 0;
    size_t live = 0;
    for (const auto& [scene_name, scene] : root->getSceneManagers()) {
        (void)scene_name;
        for (const auto& [name, object] :
             scene->getMovableObjects(PU::ParticleSystemFactory::PU_FACTORY_TYPE_NAME)) {
            auto* system = static_cast<PU::ParticleSystem*>(object);
            const auto found = entries.find(system);
            if (found == entries.end()) continue;
            ++live;
            WpbSystemEntry& entry = found->second;
            if (entry.name != name) continue;
            ++systems;
            for (size_t t = 0; t < system->getNumTechniques(); ++t) {
                PU::ParticleTechnique* technique = system->getTechnique(t);
                if (technique == nullptr) continue;
                for (size_t e = 0; e < technique->getNumEmitters(); ++e) {
                    const PU::ParticleEmitter* emitter = technique->getEmitter(e);
                    for (WpbEmitRecord& record : entry.emitters) {
                        if (record.emitter == emitter && wpb_apply(record, scale)) ++rescaled;
                    }
                }
            }
        }
    }
    if (entries.size() > live + 256) wpb_prune();
    if (tl::core::wpb_r5_log()) {
        const auto micros = std::chrono::duration_cast<std::chrono::microseconds>(
                                std::chrono::steady_clock::now() - began)
                                .count();
        TL_LOG_INFO("wpb r5emit: level %d, emission x%.2f: %zu emitter(s) of %zu system(s) rescaled "
                    "in %lld us",
                    level, static_cast<double>(scale), rescaled, systems,
                    static_cast<long long>(micros));
    }
}
#endif

void start_torchlight_particle(TorchlightParticle& particle) {
    if (particle.system == nullptr) return;
""")

# --- particle_wrappers.cpp: forget a system the wrapper destroys -----------------------------------
edit(PW, """        forget_idle_candidate(particle.system);
#endif
""", """        forget_idle_candidate(particle.system);
        wpb_forget_system(particle.system);
#endif
""")

# --- particle_wrappers.cpp: the stub without ParticleUniverse --------------------------------------
edit(PW, """void sweep_idle_torchlight_particles() {}
#endif
""", """void sweep_idle_torchlight_particles() {}
void wpb_poll_emission_scale() {}
#endif
""")

# --- particle_wrappers.h ------------------------------------------------------------------------------
edit(PH, """void sweep_idle_torchlight_particles();
#endif
""", """void sweep_idle_torchlight_particles();

/// wpb round 5 (ArkOS, r5emit): once per frame on the main thread, outside ParticleUniverse's
/// update. When the frame-budget governor's level changes, every live system built by the wrapper
/// has its eligible emitters' rates rebuilt for the level (L1 x0.75, L2 x0.55, L3 x0.40 of today's;
/// level 0 today's exactly). Otherwise one int compare. TL_WPB_OFF=1/all/r5/r5emit turns it off.
void wpb_poll_emission_scale();
#endif
""")

# --- particle_universe.cpp: the poll, every frame (Renderer::Impl::advance) -------------------------
edit(PU, """void ParticleUniverseHost::set_game_paused(bool paused) {
    if (!running_) return;
    ParticleUniverse::ParticleSystemManager::getSingletonPtr()->setGamePaused(paused);
}
""", """void ParticleUniverseHost::set_game_paused(bool paused) {
    if (!running_) return;
    ParticleUniverse::ParticleSystemManager::getSingletonPtr()->setGamePaused(paused);
#if defined(TL_PLATFORM_ARKOS)
    // wpb r5emit: `Renderer::Impl::advance` runs this every frame, before the scene renders
    // (outside ParticleUniverse's update): emission follows the governor's level here.
    wpb_poll_emission_scale();
#endif
}
""")
