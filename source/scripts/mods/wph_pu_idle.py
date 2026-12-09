"""WP-D (update-rate trades), part `pu`: on ArkOS a looping, stationary, world-placed ParticleUniverse
system that has been outside the player's camera (with a margin) for 0.3 s stops being stepped until it
is back in view; it resumes from where it froze. Done by disabling the system's own OGRE frame-time
controller (ControllerManager skips a disabled controller), so the system's state, timers and the
game's start/stop/pause logic are untouched. Never for: IS LIGHT / Light-renderer systems (they feed
the light map), NO CULLING systems, systems with an authored non-visible timeout, systems that do not
loop, systems carried by a unit (TagPoint, or re-parented away from their own node), moving systems.
Off switch: TL_WPD_OFF=1 / all / pu (comma list).

Part `map` (minimap into a half-rate render texture) is NOT in this script: see the report.

Note on the library's own non-visible timeout (setNonVisibleUpdateTimeout): Torchlight's fork writes
mLastVisibleFrame only in notifyCurrentCamera (when the camera handed in changes) and at attach/start,
never from rendering, so with one camera it would freeze systems that ARE on screen. Not used."""
from _modlib import edit

PW = "src/render/particle_wrappers.cpp"
PH = "src/render/particle_wrappers.h"
PU = "src/render/particle_universe.cpp"

# --- particle_wrappers.cpp: includes ------------------------------------------------------------
edit(PW, """#include "render/depth_buffer.h"
""", """#include "render/depth_buffer.h"

#if defined(TL_PLATFORM_ARKOS)
#include <cstdlib>
#include <string>
#include <unordered_map>

#include <OgreController.h>
#include <OgreRoot.h>
#include <OgreSphere.h>
#include <OgreTimer.h>
#endif
""")

# --- particle_wrappers.cpp: forward declaration for build_torchlight_particle ----------------------
edit(PW, """bool can_build_torchlight_particle(const CmpScene& layout, const CmpNode& node, std::string* why) {
""", """#if defined(TL_PLATFORM_ARKOS)
namespace {
void register_idle_candidate(const ParticleBuildContext& context, const TorchlightParticle& out);
}  // namespace
#endif

bool can_build_torchlight_particle(const CmpScene& layout, const CmpNode& node, std::string* why) {
""")

# --- particle_wrappers.cpp: the idle freeze itself -------------------------------------------------
edit(PW, """void start_torchlight_particle(TorchlightParticle& particle) {
""", """#if defined(TL_PLATFORM_ARKOS)
namespace {

/// WP-D's switch: TL_WPD_OFF unset = every part on; "1" or "all" = all off; otherwise a comma
/// list of the parts that are off ("pu", "map").
bool wpd_part_enabled(const char* part) {
    const char* env = std::getenv("TL_WPD_OFF");
    if (env == nullptr) return true;
    const std::string list(env);
    size_t start = 0;
    while (start <= list.size()) {
        size_t end = list.find(',', start);
        if (end == std::string::npos) end = list.size();
        const std::string token = list.substr(start, end - start);
        if (token == "1" || token == "all" || token == part) return false;
        start = end + 1;
    }
    return true;
}

bool idle_freeze_enabled() {
    static const bool on = [] {
        const bool enabled = wpd_part_enabled("pu");
        TL_LOG_INFO("wpd pu: off-screen ambient particles %s",
                    enabled ? "freeze after 0.3 s (TL_WPD_OFF=pu to keep them running)"
                            : "keep running (TL_WPD_OFF)");
        return enabled;
    }();
    return on;
}

/// How long a system must be out of view before it stops being stepped, and the margin (world
/// units) around its node and its bounds that still counts as in view.
constexpr unsigned long kIdleFreezeMs = 300;
constexpr float kIdleViewMargin = 6.0f;
constexpr float kIdleBoundsMargin = 2.0f;

/// The system's own frame-time controller (`ParticleSystem::mTimeController`, protected; made on
/// attach, destroyed on detach), reached through a pointer to member taken in a derived class.
struct TimeControllerAccess : PU::ParticleSystem {
    static auto member() { return &TimeControllerAccess::mTimeController; }
};

Ogre::Controller<Ogre::Real>* time_controller(PU::ParticleSystem* system) {
    return system->*TimeControllerAccess::member();
}

/// What the wrapper knows of a system it built. Keyed by the system's address; only ever looked up
/// with a live system from a scene manager's list, so an entry left by a system destroyed elsewhere
/// is never dereferenced (and is overwritten if the address comes back as a new wrapper system).
struct IdleEntry {
    /// The wrapper's own node; a system found hanging anywhere else is carried and never frozen.
    const Ogre::SceneNode* own_node = nullptr;
    /// The player's camera the system was built for (checked against the scene's cameras).
    const Ogre::Camera* camera = nullptr;
    /// Looping, not light-feeding, not NO CULLING, no authored non-visible timeout.
    bool eligible = false;
    bool hidden = false;
    unsigned long hidden_since = 0;
    Ogre::Vector3 last_position = Ogre::Vector3::ZERO;
    /// The controller this sweep disabled, or null.
    Ogre::Controller<Ogre::Real>* frozen = nullptr;
};

std::unordered_map<const PU::ParticleSystem*, IdleEntry>& idle_entries() {
    static std::unordered_map<const PU::ParticleSystem*, IdleEntry> entries;
    return entries;
}

void thaw_idle(PU::ParticleSystem* system, IdleEntry& entry) {
    if (entry.frozen != nullptr) {
        // A controller made again since (detach/attach) is a new, enabled one; the old is gone.
        Ogre::Controller<Ogre::Real>* current = time_controller(system);
        if (current == entry.frozen) current->setEnabled(true);
        entry.frozen = nullptr;
    }
}

bool system_feeds_light(const PU::ParticleSystem* system) {
    for (size_t t = 0; t < system->getNumTechniques(); ++t) {
        PU::ParticleTechnique* technique = system->getTechnique(t);
        if (technique->isNoCull()) return true;
        const PU::ParticleRenderer* renderer = technique->getRenderer();
        if (renderer != nullptr && renderer->getRendererType() == "Light") return true;
    }
    return false;
}

void register_idle_candidate(const ParticleBuildContext& context, const TorchlightParticle& out) {
    if (out.system == nullptr || !idle_freeze_enabled()) return;
    IdleEntry entry;
    entry.own_node = out.node;
    entry.camera = context.camera;
    entry.eligible = context.camera != nullptr && !out.is_light && cparticle_system_loops(out) &&
                     !system_feeds_light(out.system) &&
                     !(out.system->getNonVisibleUpdateTimeout() > 0.0f);
    idle_entries()[out.system] = entry;
}

void forget_idle_candidate(PU::ParticleSystem* system) {
    auto& entries = idle_entries();
    const auto found = entries.find(system);
    if (found == entries.end()) return;
    thaw_idle(system, found->second);
    entries.erase(found);
}

bool idle_in_view(const Ogre::Camera* camera, PU::ParticleSystem* system,
                  const Ogre::Vector3& position) {
    if (camera->isVisible(Ogre::Sphere(position, kIdleViewMargin))) return true;
    const Ogre::AxisAlignedBox& bounds = system->getWorldBoundingBox(true);
    if (bounds.isNull()) return false;
    if (bounds.isInfinite()) return true;
    const Ogre::Vector3 margin(kIdleBoundsMargin, kIdleBoundsMargin, kIdleBoundsMargin);
    return camera->isVisible(
        Ogre::AxisAlignedBox(bounds.getMinimum() - margin, bounds.getMaximum() + margin));
}

}  // namespace

void sweep_idle_torchlight_particles() {
    if (!idle_freeze_enabled()) return;
    auto& entries = idle_entries();
    if (entries.empty()) return;
    Ogre::Root* root = Ogre::Root::getSingletonPtr();
    if (root == nullptr) return;
    const unsigned long now = root->getTimer()->getMilliseconds();
    size_t live = 0;
    for (const auto& [scene_name, scene] : root->getSceneManagers()) {
        (void)scene_name;
        const auto& systems =
            scene->getMovableObjects(PU::ParticleSystemFactory::PU_FACTORY_TYPE_NAME);
        if (systems.empty()) continue;
        const auto& cameras = scene->getCameras();
        for (const auto& [name, object] : systems) {
            (void)name;
            auto* system = static_cast<PU::ParticleSystem*>(object);
            const auto found = entries.find(system);
            if (found == entries.end()) continue;
            ++live;
            IdleEntry& entry = found->second;
            if (!entry.eligible) continue;
            Ogre::SceneNode* parent = system->getParentSceneNode();
            const Ogre::Node* holder = parent != nullptr ? parent->getParent() : nullptr;
            bool camera_live = false;
            for (const auto& [camera_name, camera] : cameras) {
                (void)camera_name;
                if (camera == entry.camera) camera_live = true;
            }
            // In the world on its own node (whose parent is the root or the root's direct child,
            // the view's particle holder), started and shown: anything else runs as before.
            const bool placed = parent != nullptr && parent == entry.own_node &&
                                !system->isParentTagPoint() && holder != nullptr &&
                                (holder->getParent() == nullptr ||
                                 holder->getParent()->getParent() == nullptr);
            if (!camera_live || !placed || !system->getVisible() || !parent->isInSceneGraph() ||
                system->getState() != PU::ParticleSystem::PSS_STARTED) {
                thaw_idle(system, entry);
                entry.hidden = false;
                continue;
            }
            const Ogre::Vector3 position = parent->_getDerivedPosition();
            const bool moved = position.squaredDistance(entry.last_position) > 1e-6f;
            entry.last_position = position;
            if (moved || idle_in_view(entry.camera, system, position)) {
                thaw_idle(system, entry);
                entry.hidden = false;
                continue;
            }
            if (!entry.hidden) {
                entry.hidden = true;
                entry.hidden_since = now;
                continue;
            }
            if (entry.frozen == nullptr && now - entry.hidden_since >= kIdleFreezeMs) {
                Ogre::Controller<Ogre::Real>* controller = time_controller(system);
                if (controller != nullptr && controller->getEnabled()) {
                    controller->setEnabled(false);
                    entry.frozen = controller;
                }
            }
        }
    }
    // Entries of systems destroyed past the wrapper (a scene's own teardown): dropped once they
    // pile up, keeping the live ones (looked up again by live pointers only).
    if (entries.size() > live + 512) {
        std::unordered_map<const PU::ParticleSystem*, IdleEntry> kept;
        for (const auto& [scene_name, scene] : root->getSceneManagers()) {
            (void)scene_name;
            for (const auto& [name, object] :
                 scene->getMovableObjects(PU::ParticleSystemFactory::PU_FACTORY_TYPE_NAME)) {
                (void)name;
                const auto found = entries.find(static_cast<PU::ParticleSystem*>(object));
                if (found != entries.end()) kept.emplace(found->first, found->second);
            }
        }
        entries.swap(kept);
    }
}
#endif

void start_torchlight_particle(TorchlightParticle& particle) {
""")

# --- particle_wrappers.cpp: register each system once it is built ---------------------------------
edit(PW, """            out.finite_window = std::max(out.finite_window, window);
        }
    }
    return true;
}
""", """            out.finite_window = std::max(out.finite_window, window);
        }
    }
#if defined(TL_PLATFORM_ARKOS)
    register_idle_candidate(context, out);
#endif
    return true;
}
""")

# --- particle_wrappers.cpp: forget it when the wrapper destroys it -----------------------------------
edit(PW, """        particle.system->detachFromParent();
        PU::ParticleSystemManager::getSingletonPtr()->destroyParticleSystem(particle.system, scene);
""", """#if defined(TL_PLATFORM_ARKOS)
        forget_idle_candidate(particle.system);
#endif
        particle.system->detachFromParent();
        PU::ParticleSystemManager::getSingletonPtr()->destroyParticleSystem(particle.system, scene);
""")

# --- particle_wrappers.cpp: the stub without ParticleUniverse --------------------------------------
edit(PW, """void destroy_torchlight_particle(Ogre::SceneManager*, TorchlightParticle&) {}
""", """void destroy_torchlight_particle(Ogre::SceneManager*, TorchlightParticle&) {}
#if defined(TL_PLATFORM_ARKOS)
void sweep_idle_torchlight_particles() {}
#endif
""")

# --- particle_wrappers.h: the sweep ------------------------------------------------------------------
edit(PH, """void destroy_torchlight_particle(Ogre::SceneManager* scene, TorchlightParticle& particle);
""", """void destroy_torchlight_particle(Ogre::SceneManager* scene, TorchlightParticle& particle);

#if defined(TL_PLATFORM_ARKOS)
/// WP-D (ArkOS): a looping, stationary, world-placed system out of its camera's view (with a
/// margin) for 0.3 s stops being stepped (its frame-time controller disabled) until it is in view
/// again. Every frame, before the scene renders. TL_WPD_OFF=1/all/pu turns it off.
void sweep_idle_torchlight_particles();
#endif
""")

# --- particle_universe.cpp: run the sweep every frame, with the falloff position --------------------
edit(PU, """#include "render/particle_universe.h"
""", """#include "render/particle_universe.h"

#if defined(TL_PLATFORM_ARKOS)
#include "render/particle_wrappers.h"
#endif
""")

edit(PU, """    ParticleUniverse::ParticleSystemManager::getSingletonPtr()->setFalloffPosition(position);
}
""", """    ParticleUniverse::ParticleSystemManager::getSingletonPtr()->setFalloffPosition(position);
#if defined(TL_PLATFORM_ARKOS)
    // `CGameClient::updateIngame` runs this every frame before the scene renders: off-screen
    // ambient systems stop (or resume) being stepped here (particle_wrappers.h).
    sweep_idle_torchlight_particles();
#endif
}
""")
