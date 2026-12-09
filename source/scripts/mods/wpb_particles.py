"""WP-B (Stage 1.3 of PERF.md): fewer particles on ArkOS, by `particles=` in config.txt (core/perf_tuning.h).
At 1.0 (the default) nothing changes. Below it: visual quotas and emission rates times the factor, except
techniques that feed the light map (IS LIGHT), techniques marked NO CULLING, and counts of 2 or fewer; the
manager's falloff, particle steps a second and particle store move toward 42 units, 30 and 8000."""
from _modlib import edit

PU = "src/render/particle_universe.cpp"
PW = "src/render/particle_wrappers.cpp"

# --- particle_universe.cpp: the manager's falloff, step rate and store ------------------------------------
edit(PU, """#include <cstdio>
#include <map>
#include <string>
""", """#include <cstdio>
#include <map>
#include <string>

#if defined(TL_PLATFORM_ARKOS)
#include <algorithm>
#include <cmath>

#include "core/perf_tuning.h"
#endif
""")

edit(PU, """    auto* manager = ParticleUniverse::ParticleSystemManager::getSingletonPtr();
    manager->setMaxNumberOfParticles(20000);
    manager->setParticleFalloff(130.0f);
    // The same: systems step 1 / `PARTICLEFPS` seconds at a time, the
    // setting's default 40 (`CSettings::CSettings`); the high particle
    // detail's too (`KParticleFPSDetail` 20, 30, 40).
    ParticleUniverse::ParticleSystemManager::setParticleFPS(40.0f);
""", """    auto* manager = ParticleUniverse::ParticleSystemManager::getSingletonPtr();
    float max_particles = 20000.0f;
    float falloff = 130.0f;
    float particle_fps = 40.0f;
#if defined(TL_PLATFORM_ARKOS)
    // The handheld's fewer particles (`particles=` in config.txt, core/perf_tuning.h): at 1.0
    // the game's own values; from 1.0 down to 0.6 they move in step to a falloff of 42 units,
    // 30 steps a second and a store of 8000, and below 0.6 the store keeps shrinking with the
    // factor (the falloff and the step rate stay). Quotas and emission rates are scaled where
    // the wrappers build each system (particle_wrappers.cpp).
    {
        const float factor = tl::perf::particles();
        const float t = std::clamp((1.0f - factor) / 0.4f, 0.0f, 1.0f);
        falloff = 130.0f + (42.0f - 130.0f) * t;
        particle_fps = std::round(40.0f + (30.0f - 40.0f) * t);
        max_particles =
            std::round((20000.0f + (8000.0f - 20000.0f) * t) * std::min(1.0f, factor / 0.6f));
        TL_LOG_INFO("particles: factor %.2f, falloff %.1f, fps %.0f, max %.0f",
                    static_cast<double>(factor), static_cast<double>(falloff),
                    static_cast<double>(particle_fps), static_cast<double>(max_particles));
    }
#endif
    manager->setMaxNumberOfParticles(static_cast<unsigned int>(max_particles));
    manager->setParticleFalloff(falloff);
    // The same: systems step 1 / `PARTICLEFPS` seconds at a time, the
    // setting's default 40 (`CSettings::CSettings`); the high particle
    // detail's too (`KParticleFPSDetail` 20, 30, 40).
    ParticleUniverse::ParticleSystemManager::setParticleFPS(particle_fps);
""")

# --- particle_wrappers.cpp: each system's visual quota and its emitters' rates ----------------------------
edit(PW, """#include "core/log.h"

#if defined(TL_HAVE_PARTICLEUNIVERSE)
""", """#include "core/log.h"

#if defined(TL_PLATFORM_ARKOS)
#include "core/perf_tuning.h"
#endif

#if defined(TL_HAVE_PARTICLEUNIVERSE)
""")

edit(PW, """    return dynamic_from_array(read_floats(node, index));
}
""", """    return dynamic_from_array(read_floats(node, index));
}

#if defined(TL_PLATFORM_ARKOS)
/// The handheld's fewer particles: `particles=` in config.txt (core/perf_tuning.h), read once;
/// 1.0, the default, scales nothing.
float handheld_particles() {
    static const float factor = tl::perf::particles();
    return factor;
}

/// The entries of a `getDynPropFromArray` array that are values - not its kind, nor a curve's
/// times - by `dynamic_from_array`'s own rules, so scaling them scales every value the attribute
/// gives. A malformed array (made a fixed 0) has none.
std::vector<size_t> dynamic_value_slots(const std::vector<float>& values) {
    std::vector<size_t> slots;
    if (values.empty()) return slots;
    const int kind = static_cast<int>(values[0]);
    const int rest = static_cast<int>(values.size()) - 1;
    switch (kind) {
        case 0:
            if (rest > 0) slots.push_back(1);
            break;
        case 1:
            if (rest > 1) slots.insert(slots.end(), {size_t{1}, size_t{2}});
            break;
        case 2:
        case 3:
            if (rest > 1 && (rest & 1) == 0) {
                for (int i = 0; i < rest; i += 2) slots.push_back(static_cast<size_t>(i + 2));
            }
            break;
        case 4:
        case 5:
            if (rest > 1 && rest == (rest / 3) * 3) {
                for (int i = 0; i < rest; i += 3) {
                    slots.push_back(static_cast<size_t>(i + 2));
                    slots.push_back(static_cast<size_t>(i + 3));
                }
            }
            break;
        default: break;
    }
    return slots;
}

/// A count the handheld cuts: times the factor and rounded, but one of 2 or fewer is kept and
/// none is brought below 2.
float handheld_count(float value, float factor) {
    if (!(value > 2.0f)) return value;
    return std::max(2.0f, std::round(value * factor));
}
#endif
""")

edit(PW, """/// An `Emitter` node's properties, in `CParticleEmitterWrapperDescriptor`'s
/// registration order.
void read_emitter(""", """#if defined(TL_PLATFORM_ARKOS)
/// The handheld's fewer particles on one emitter, once its node is read: the emission rate
/// times the factor. A burst (an emit duration of 0 throughout: the whole rate released at once)
/// is a count - rounded, kept when 2 or fewer, never cut below 2. Left alone: an emitter whose
/// technique feeds the light map (IS LIGHT) or is marked NO CULLING. The rate is made again from
/// the node's array (or the constructor's 15 a second), scaled, so no attribute is read here (a
/// random one would draw from the game's `rand()`).
void scale_emission_for_handheld(EmitterWrapper& wrapper, const CmpNode& node) {
    const float factor = handheld_particles();
    if (!(factor < 1.0f) || wrapper.parent == nullptr || wrapper.parent->technique == nullptr) return;
    if (wrapper.parent->is_light || wrapper.parent->technique->isNoCull()) return;
    namespace f = cmp_field::emitter;
    std::vector<float> rate =
        node.field(f::kEmitRate) ? read_floats(node, f::kEmitRate) : std::vector<float>{0.0f, 15.0f};
    const std::vector<float> duration = node.field(f::kEmitDuration)
                                            ? read_floats(node, f::kEmitDuration)
                                            : std::vector<float>{0.0f, 1.0f};
    bool burst = true;
    for (const size_t slot : dynamic_value_slots(duration)) {
        if (duration[slot] != 0.0f) burst = false;
    }
    for (const size_t slot : dynamic_value_slots(rate)) {
        rate[slot] = burst ? handheld_count(rate[slot], factor) : rate[slot] * factor;
    }
    wrapper.emitter->setDynEmissionRate(dynamic_from_array(rate));
}
#endif

/// An `Emitter` node's properties, in `CParticleEmitterWrapperDescriptor`'s
/// registration order.
void read_emitter(""")

edit(PW, """    if (read_bool(node, f::kCircleFixed, b)) wrapper.set_circle_fixed(b);
}
""", """    if (read_bool(node, f::kCircleFixed, b)) wrapper.set_circle_fixed(b);
#if defined(TL_PLATFORM_ARKOS)
    scale_emission_for_handheld(wrapper, node);
#endif
}
""")

edit(PW, """    if (read_float(node, f::kVRate, x)) tech.v_scroll = x;
""", """    if (read_float(node, f::kVRate, x)) tech.v_scroll = x;
#if defined(TL_PLATFORM_ARKOS)
    // The handheld's fewer particles: the visual quota (the node's, or the constructor's 50)
    // times the factor, rounded, one of 2 or fewer kept and none cut below 2 - unless the
    // technique feeds the light map (IS LIGHT) or is marked NO CULLING, both read above.
    {
        const float factor = handheld_particles();
        if (factor < 1.0f && !tech.is_light && !tech.technique->isNoCull()) {
            const float quota = static_cast<float>(tech.technique->getVisualParticleQuota());
            tech.technique->setVisualParticleQuota(
                static_cast<size_t>(handheld_count(quota, factor)));
        }
    }
#endif
""")
