"""wpd round 2 (ArkOS speed): render-side per-frame sweeps made cheaper. Applied after the shared
mods (round 1's wph_pu_idle.py and wpg_script.py), anchored on the code they produce.

Part `sweep`: round 1's idle-particle sweep (sweep_idle_torchlight_particles) runs every 4th frame
  instead of every frame, at once on the first call and whenever the falloff position moved more
  than 3 world units since the last sweep (camera cut, teleport, portal). Inside the sweep, "is
  the entry's camera among this scene's cameras" is answered once per scene per camera, not per
  system. An off-screen ambient system freezes/resumes up to 3 frames later than before, inside
  the sweep's 6-unit view margin; the 300 ms freeze threshold (OGRE timer) is unchanged.
Part `light`: update_unit_lights() writes a node's light (set_node_light: a custom parameter on
  every SubEntity and a UserObjectBindings bool, recursively) only when its (scale, outline)
  changed, its direct structure changed (attached objects, their meshes and mesh load state, what
  hangs off their bones, child nodes), it is new, or 30 frames passed since its last full write
  (the net for deeper changes; staggered per node). Cache entries not visited in a frame are
  dropped (never dereferenced), so a recycled node address is treated as new. set_entity_light()
  also writes the outline bool only when it differs (exact).
Part `skin`: GpuSkinning::step's weights_agree() for an entity on the GPU is remembered per entity,
  keyed by its mesh (and the mesh's load state count), its submeshes' material pointers and a
  version of the marked-materials map; a pure function of those, so the answer is identical.

Switch: TL_WPD_OFF (round 1's): unset = all on; 1/all = all off; r2 = this round's parts off;
otherwise a comma list (sweep, light, skin; round 1's pu, map). TL_WPD_CHECK=1 verifies: `light`
compares every skipped node against what would be written; `skin` recomputes the remembered
answer; `sweep` logs sweeps run and forced per 5 s."""
from _modlib import ROOT, edit, edit_all  # noqa: F401


def put(rel, old, new):
    """edit() that is skipped when its new text is there already (new text may contain old)."""
    if new in (ROOT / rel).read_text(encoding="utf-8"):
        return
    edit(rel, old, new)


UOH = "src/render/unit_opacity.h"
UO = "src/render/unit_opacity.cpp"
RP = "src/render/renderer_player.cpp"
PW = "src/render/particle_wrappers.cpp"
PU = "src/render/particle_universe.cpp"
GSH = "src/render/gpu_skinning.h"
GS = "src/render/gpu_skinning.cpp"

# =================================================================================================
# unit_opacity.h / .cpp: the round's switch, the light signature and check
# =================================================================================================
put(UOH, """bool entity_outline_hidden(const Ogre::Entity* entity);
""", """bool entity_outline_hidden(const Ogre::Entity* entity);

#if defined(TL_PLATFORM_ARKOS)
/// PORT (ArkOS speed, wpd round 2): TL_WPD_OFF read as round 1's switch: unset = every part on;
/// "1" or "all" = all off; "r2" = this round's parts ("sweep", "light", "skin") off; otherwise a
/// comma list of the parts that are off. Not cached: callers keep the answer in a static.
bool wpd_r2_enabled(const char* part);
/// TL_WPD_CHECK=1: this round's parts verify what they skip (read once).
bool wpd_r2_check();
/// Part "light" (read once, logged at first use): update_unit_lights() writes a node's light
/// only when it changes.
bool wpd_light_enabled();
/// A fingerprint of what set_node_light() reaches directly from `node`: its attached objects,
/// each attached entity's mesh and what hangs off its bones, and its child nodes.
std::uint64_t node_light_signature(const Ogre::SceneNode* node);
/// TL_WPD_CHECK: how many entities under `node` (and off their bones) do not hold what
/// set_node_light(node, scale, outline_hidden) would write.
std::size_t node_light_mismatches(const Ogre::SceneNode* node, float scale, bool outline_hidden);
#endif
""")

put(UO, """#include <string>
#include <vector>

namespace tl::render {
""", """#include <string>
#include <vector>

#if defined(TL_PLATFORM_ARKOS)
#include <OgreMesh.h>

#include <cstdlib>

#include "core/log.h"
#endif

namespace tl::render {
""")

put(UO, """void set_entity_light(Ogre::Entity* entity, float scale, bool outline_hidden) {
""", """#if defined(TL_PLATFORM_ARKOS)
bool wpd_r2_enabled(const char* part) {
    const char* env = std::getenv("TL_WPD_OFF");
    if (env == nullptr) return true;
    const std::string list(env);
    const std::string name(part);
    size_t start = 0;
    while (start <= list.size()) {
        size_t end = list.find(',', start);
        if (end == std::string::npos) end = list.size();
        const std::string token = list.substr(start, end - start);
        if (token == "1" || token == "all" || token == "r2" || token == name) return false;
        start = end + 1;
    }
    return true;
}

bool wpd_r2_check() {
    static const bool on = [] {
        const char* env = std::getenv("TL_WPD_CHECK");
        return env != nullptr && env[0] == '1';
    }();
    return on;
}

bool wpd_light_enabled() {
    static const bool on = [] {
        // Opt-in (TL_WPD_LIGHT=1) until its address signature also covers re-created entities and child nodes
        // (the round-2 review): an entity re-made at a freed address could miss its light for a few frames.
        const char* opt = std::getenv("TL_WPD_LIGHT");
        const bool enabled = wpd_r2_enabled("light") && opt != nullptr && opt[0] == '1';
        TL_LOG_INFO("wpd light: unit lights %s",
                    enabled ? "written only when they change (TL_WPD_OFF=light to write every frame)"
                            : "written every frame (TL_WPD_OFF)");
        return enabled;
    }();
    return on;
}

namespace {
void mix_signature(std::uint64_t& h, std::uint64_t v) {
    h ^= v + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
}
}  // namespace

std::uint64_t node_light_signature(const Ogre::SceneNode* node) {
    if (node == nullptr) return 0;
    std::uint64_t h = 0xcbf29ce484222325ULL;
    mix_signature(h, node->numAttachedObjects());
    mix_signature(h, node->numChildren());
    for (const Ogre::MovableObject* object : node->getAttachedObjects()) {
        mix_signature(h, reinterpret_cast<std::uintptr_t>(object));
        if (const auto* entity = dynamic_cast<const Ogre::Entity*>(object)) {
            const Ogre::Mesh* mesh = entity->getMesh().get();
            mix_signature(h, reinterpret_cast<std::uintptr_t>(mesh));
            // A mesh reloaded makes the entity's sub-entities again, without their parameters.
            if (mesh != nullptr) mix_signature(h, mesh->getStateCount());
            mix_signature(h, entity->getNumSubEntities());
            mix_signature(h, entity->getAttachedObjects().size());
            for (const Ogre::MovableObject* worn : entity->getAttachedObjects()) {
                mix_signature(h, reinterpret_cast<std::uintptr_t>(worn));
            }
        }
    }
    for (const Ogre::Node* child : node->getChildren()) {
        mix_signature(h, reinterpret_cast<std::uintptr_t>(child));
    }
    return h;
}
#endif

void set_entity_light(Ogre::Entity* entity, float scale, bool outline_hidden) {
""")

put(UO, """    entity->getUserObjectBindings().setUserAny(kOutlineHiddenKey, Ogre::Any(outline_hidden));
    for (Ogre::MovableObject* object : entity->getAttachedObjects()) {
""", """#if defined(TL_PLATFORM_ARKOS)
    {
        // PORT (ArkOS speed, wpd light): the flag written only when it differs (exact).
        Ogre::UserObjectBindings& bindings = entity->getUserObjectBindings();
        const Ogre::Any& held = bindings.getUserAny(kOutlineHiddenKey);
        if (!wpd_light_enabled() || !held.has_value() ||
            Ogre::any_cast<bool>(held) != outline_hidden) {
            bindings.setUserAny(kOutlineHiddenKey, Ogre::Any(outline_hidden));
        }
    }
#else
    entity->getUserObjectBindings().setUserAny(kOutlineHiddenKey, Ogre::Any(outline_hidden));
#endif
    for (Ogre::MovableObject* object : entity->getAttachedObjects()) {
""")

put(UO, """float entity_opacity(const Ogre::Entity* entity) {
""", """#if defined(TL_PLATFORM_ARKOS)
namespace {
std::size_t entity_light_mismatches(const Ogre::Entity* entity, float scale, bool outline_hidden) {
    if (entity == nullptr) return 0;
    std::size_t bad = 0;
    const Ogre::Vector4 value(scale, 0.0f, 0.0f, 0.0f);
    for (size_t i = 0; i < entity->getNumSubEntities(); ++i) {
        const Ogre::SubEntity* sub = entity->getSubEntity(i);
        if (!sub->hasCustomParameter(kRunicLightScaleParam) ||
            !(sub->getCustomParameter(kRunicLightScaleParam) == value)) {
            ++bad;
            break;
        }
    }
    const Ogre::Any& held = entity->getUserObjectBindings().getUserAny(kOutlineHiddenKey);
    if (!held.has_value() || Ogre::any_cast<bool>(held) != outline_hidden) ++bad;
    for (const Ogre::MovableObject* object : entity->getAttachedObjects()) {
        if (const auto* worn = dynamic_cast<const Ogre::Entity*>(object)) {
            bad += entity_light_mismatches(worn, scale, outline_hidden);
        }
    }
    return bad;
}
}  // namespace

std::size_t node_light_mismatches(const Ogre::SceneNode* node, float scale, bool outline_hidden) {
    if (node == nullptr) return 0;
    std::size_t bad = 0;
    for (const Ogre::MovableObject* object : node->getAttachedObjects()) {
        if (const auto* entity = dynamic_cast<const Ogre::Entity*>(object)) {
            bad += entity_light_mismatches(entity, scale, outline_hidden);
        }
    }
    for (const Ogre::Node* child : node->getChildren()) {
        bad += node_light_mismatches(dynamic_cast<const Ogre::SceneNode*>(child), scale,
                                     outline_hidden);
    }
    return bad;
}
#endif

float entity_opacity(const Ogre::Entity* entity) {
""")

# =================================================================================================
# renderer_player.cpp: update_unit_lights() through the cache
# =================================================================================================
put(RP, """#include "render/unit_opacity.h"

namespace tl::render {
namespace {
""", """#include "render/unit_opacity.h"

#if defined(TL_PLATFORM_ARKOS)
#include <chrono>
#include <cstdint>
#include <unordered_map>

#include "core/log.h"
#endif

namespace tl::render {
namespace {
""")

put(RP, """std::string die_animation(tl::core::LevelScript* owner, int64_t node) {
    return owner != nullptr ? owner->death_animation(node) : std::string();
}
}  // namespace
""", """std::string die_animation(tl::core::LevelScript* owner, int64_t node) {
    return owner != nullptr ? owner->death_animation(node) : std::string();
}

#if defined(TL_PLATFORM_ARKOS)
/// PORT (ArkOS speed, wpd light): what update_unit_lights() last wrote to a node. Keyed by the
/// node's address, never dereferenced: an entry not visited in a frame is dropped, so a node
/// that goes away (and an address that comes back as another node) is written afresh.
struct LightMemo {
    float scale = 0.0f;
    bool outline_hidden = false;
    std::uint64_t signature = 0;
    std::uint64_t applied = 0;  ///< the frame of the last full set_node_light()
    std::uint64_t seen = 0;     ///< the frame it was last visited
};

/// Frames after which a node is written again even unchanged: the net for a change deeper than
/// node_light_signature() sees (an item worn on a worn item).
constexpr std::uint64_t kLightFullApplyFrames = 30;

struct LightMemos {
    std::unordered_map<const Ogre::SceneNode*, LightMemo> nodes;
    std::uint64_t frame = kLightFullApplyFrames;
    // TL_WPD_CHECK counters, since the last report.
    unsigned long applied = 0;
    unsigned long skipped = 0;
    unsigned long mismatched = 0;
    unsigned long mismatches_logged = 0;
    std::chrono::steady_clock::time_point report = std::chrono::steady_clock::now();
};

LightMemos& light_memos() {
    static LightMemos memos;
    return memos;
}

/// set_node_light(), skipped when the node holds these values already (see LightMemo).
void apply_unit_light(Ogre::SceneNode* node, float scale, bool outline_hidden) {
    if (node == nullptr) return;
    if (!wpd_light_enabled()) {
        set_node_light(node, scale, outline_hidden);
        return;
    }
    LightMemos& memos = light_memos();
    const std::uint64_t signature = node_light_signature(node);
    const auto [found, fresh] = memos.nodes.try_emplace(node);
    LightMemo& memo = found->second;
    memo.seen = memos.frame;
    if (!fresh && memo.scale == scale && memo.outline_hidden == outline_hidden &&
        memo.signature == signature && memos.frame - memo.applied < kLightFullApplyFrames) {
        ++memos.skipped;
        if (wpd_r2_check()) {
            const std::size_t bad = node_light_mismatches(node, scale, outline_hidden);
            if (bad > 0) {
                ++memos.mismatched;
                if (memos.mismatches_logged < 8) {
                    ++memos.mismatches_logged;
                    TL_LOG_WARN("wpd light check: node %p skipped at scale %.4f outline %d, but "
                                "%zu entit%s hold another light",
                                static_cast<const void*>(node), static_cast<double>(scale),
                                outline_hidden ? 1 : 0, bad, bad == 1 ? "y" : "ies");
                }
            }
        }
        return;
    }
    set_node_light(node, scale, outline_hidden);
    ++memos.applied;
    memo.scale = scale;
    memo.outline_hidden = outline_hidden;
    memo.signature = signature;
    // A new node's next net write is staggered by its address, so nodes that appear together
    // (a level's load) are not all written again in the same frame.
    memo.applied = fresh ? memos.frame - (reinterpret_cast<std::uintptr_t>(node) >> 4) %
                                             kLightFullApplyFrames
                         : memos.frame;
}

void begin_unit_lights() {
    if (!wpd_light_enabled()) return;
    ++light_memos().frame;
}

void end_unit_lights() {
    if (!wpd_light_enabled()) return;
    LightMemos& memos = light_memos();
    for (auto it = memos.nodes.begin(); it != memos.nodes.end();) {
        if (it->second.seen != memos.frame) {
            it = memos.nodes.erase(it);
        } else {
            ++it;
        }
    }
    if (!wpd_r2_check()) return;
    const auto now = std::chrono::steady_clock::now();
    if (now - memos.report < std::chrono::seconds(5)) return;
    TL_LOG_INFO("wpd light check: %lu node writes, %lu skipped, %lu skipped with a mismatch, "
                "%zu nodes cached (5 s)",
                memos.applied, memos.skipped, memos.mismatched, memos.nodes.size());
    memos.applied = memos.skipped = memos.mismatched = 0;
    memos.report = now;
}
#endif
}  // namespace
""")

put(RP, """void Renderer::Impl::update_unit_lights(const Ogre::Vector3& focus) {
    tl::core::LightFadeInput in;
""", """void Renderer::Impl::update_unit_lights(const Ogre::Vector3& focus) {
#if defined(TL_PLATFORM_ARKOS)
    begin_unit_lights();
#endif
    tl::core::LightFadeInput in;
""")

put(RP, """        const tl::core::LightOverride o = tl::core::light_override(tl::core::character_light(in));
        tl::render::set_node_light(node, o.scale, o.outline_hidden);
""", """        const tl::core::LightOverride o = tl::core::light_override(tl::core::character_light(in));
#if defined(TL_PLATFORM_ARKOS)
        apply_unit_light(node, o.scale, o.outline_hidden);
#else
        tl::render::set_node_light(node, o.scale, o.outline_hidden);
#endif
""")

put(RP, """        tl::render::set_node_light(item.node, o.scale, o.outline_hidden);
    }
}
""", """#if defined(TL_PLATFORM_ARKOS)
        apply_unit_light(item.node, o.scale, o.outline_hidden);
#else
        tl::render::set_node_light(item.node, o.scale, o.outline_hidden);
#endif
    }
#if defined(TL_PLATFORM_ARKOS)
    end_unit_lights();
#endif
}
""")

# =================================================================================================
# particle_universe.cpp: the sweep every 4th frame, or at once after a jump
# =================================================================================================
put(PU, """#if defined(TL_PLATFORM_ARKOS)
#include "render/particle_wrappers.h"
#endif
""", """#if defined(TL_PLATFORM_ARKOS)
#include "render/particle_wrappers.h"
#include "render/unit_opacity.h"

#include <chrono>
#endif
""")

put(PU, """void ParticleUniverseHost::set_falloff_position(const Ogre::Vector3& position) {
""", """#if defined(TL_PLATFORM_ARKOS)
namespace {
/// PORT (ArkOS speed, wpd sweep): the idle-particle sweep runs every kSweepEvery-th call, and
/// at once on the first call and when the falloff position moved more than kSweepJump world
/// units since the last sweep (a camera cut, teleport, portal). Nothing is held between sweeps.
constexpr unsigned kSweepEvery = 4;
constexpr float kSweepJump = 3.0f;

bool idle_sweep_due(const Ogre::Vector3& position) {
    static const bool on = [] {
        const bool enabled = wpd_r2_enabled("sweep");
        TL_LOG_INFO("wpd sweep: idle-particle sweep %s",
                    enabled ? "every 4th frame, at once after a jump (TL_WPD_OFF=sweep: every frame)"
                            : "every frame (TL_WPD_OFF)");
        return enabled;
    }();
    if (!on) return true;
    static bool first = true;
    static unsigned since = 0;
    static Ogre::Vector3 last = Ogre::Vector3::ZERO;
    ++since;
    const bool jump = first || position.squaredDistance(last) > kSweepJump * kSweepJump;
    const bool due = jump || since >= kSweepEvery;
    if (wpd_r2_check()) {
        static unsigned long runs = 0;
        static unsigned long forced = 0;
        static auto report = std::chrono::steady_clock::now();
        if (due) ++runs;
        if (jump && since < kSweepEvery) ++forced;
        const auto now = std::chrono::steady_clock::now();
        if (now - report >= std::chrono::seconds(5)) {
            TL_LOG_INFO("wpd sweep check: %lu sweeps, %lu forced by a jump (5 s)", runs, forced);
            runs = forced = 0;
            report = now;
        }
    }
    if (due) {
        first = false;
        since = 0;
        last = position;
    }
    return due;
}
}  // namespace
#endif

void ParticleUniverseHost::set_falloff_position(const Ogre::Vector3& position) {
""")

put(PU, """    // ambient systems stop (or resume) being stepped here (particle_wrappers.h).
    sweep_idle_torchlight_particles();
""", """    // ambient systems stop (or resume) being stepped here (particle_wrappers.h).
    // wpd sweep: every 4th frame, or at once after a jump (idle_sweep_due()).
    if (idle_sweep_due(position)) sweep_idle_torchlight_particles();
""")

# =================================================================================================
# particle_wrappers.cpp: the camera check once per scene and camera, not per system
# =================================================================================================
put(PW, """#include <OgreTimer.h>
#endif
""", """#include <OgreTimer.h>

#include "render/unit_opacity.h"
#endif
""")

put(PW, """        const auto& cameras = scene->getCameras();
""", """        const auto& cameras = scene->getCameras();
        // wpd sweep: the last camera asked about in this scene, and the answer.
        static const bool hoist = wpd_r2_enabled("sweep");
        const Ogre::Camera* known_camera = nullptr;
        bool known_live = false;
        bool known = false;
""")

put(PW, """            bool camera_live = false;
            for (const auto& [camera_name, camera] : cameras) {
                (void)camera_name;
                if (camera == entry.camera) camera_live = true;
            }
""", """            bool camera_live = false;
            if (hoist && known && entry.camera == known_camera) {
                camera_live = known_live;
            } else {
                for (const auto& [camera_name, camera] : cameras) {
                    (void)camera_name;
                    if (camera == entry.camera) camera_live = true;
                }
                if (hoist) {
                    known = true;
                    known_camera = entry.camera;
                    known_live = camera_live;
                }
            }
""")

# =================================================================================================
# gpu_skinning: weights_agree() remembered per entity
# =================================================================================================
put(GSH, """#include <utility>
""", """#include <utility>

#if defined(TL_PLATFORM_ARKOS)
#include <unordered_map>
#include <vector>
#endif
""")

put(GSH, """    std::map<const Ogre::Material*, std::pair<Ogre::MaterialPtr, Ogre::MaterialPtr>> cpu_copies_;
""", """    std::map<const Ogre::Material*, std::pair<Ogre::MaterialPtr, Ogre::MaterialPtr>> cpu_copies_;
#if defined(TL_PLATFORM_ARKOS)
    /// PORT (ArkOS speed, wpd skin): weights_agree() is a function of the entity's mesh, its
    /// submeshes' materials and `marked_` only; its answer is kept per entity with those inputs
    /// and asked again when any differs. Entries not visited by a step() are dropped (the key is
    /// never dereferenced).
    struct AgreeMemo {
        const Ogre::Mesh* mesh = nullptr;
        size_t mesh_state = 0;
        std::uint64_t marked_version = 0;
        std::vector<const Ogre::Material*> materials;
        std::uint64_t seen = 0;
        bool valid = false;
        bool agree = false;
    };
    bool weights_agree_memo(const Ogre::Entity* entity);
    std::unordered_map<const Ogre::Entity*, AgreeMemo> agree_memo_;
    std::uint64_t marked_version_ = 0;  ///< bumped at every change of `marked_`
    std::uint64_t steps_ = 0;
    unsigned long agree_mismatches_ = 0;
#endif
""")

put(GS, """#include "render/skinned_entities.h"
""", """#include "render/skinned_entities.h"

#if defined(TL_PLATFORM_ARKOS)
#include "render/unit_opacity.h"
#endif
""")

put(GS, """    marked_.clear();
    cpu_copies_.clear();
""", """    marked_.clear();
    cpu_copies_.clear();
#if defined(TL_PLATFORM_ARKOS)
    ++marked_version_;
    agree_memo_.clear();
#endif
""")

put(GS, """    marked_[material.get()] = Marked{material, want, weights};
""", """    marked_[material.get()] = Marked{material, want, weights};
#if defined(TL_PLATFORM_ARKOS)
    ++marked_version_;
#endif
""")

put(GS, """    marked_.clear();
}
""", """    marked_.clear();
#if defined(TL_PLATFORM_ARKOS)
    ++marked_version_;
#endif
}
""")

put(GS, """bool GpuSkinning::hand_over(Ogre::Entity* entity) {
""", """#if defined(TL_PLATFORM_ARKOS)
bool GpuSkinning::weights_agree_memo(const Ogre::Entity* entity) {
    static const bool on = [] {
        const bool enabled = wpd_r2_enabled("skin");
        TL_LOG_INFO("wpd skin: weights_agree %s",
                    enabled ? "remembered per entity (TL_WPD_OFF=skin to ask every frame)"
                            : "asked every frame (TL_WPD_OFF)");
        return enabled;
    }();
    if (!on) return weights_agree(entity);
    const Ogre::Mesh* mesh = entity->getMesh().get();
    const size_t mesh_state = mesh != nullptr ? mesh->getStateCount() : 0;
    const auto& subs = entity->getSubEntities();
    AgreeMemo& memo = agree_memo_[entity];
    memo.seen = steps_;
    bool same = memo.valid && memo.mesh == mesh && memo.mesh_state == mesh_state &&
                memo.marked_version == marked_version_ && memo.materials.size() == subs.size();
    for (size_t i = 0; same && i < subs.size(); ++i) {
        same = memo.materials[i] == subs[i]->getMaterial().get();
    }
    if (same) {
        if (wpd_r2_check() && weights_agree(entity) != memo.agree) {
            if (++agree_mismatches_ <= 8) {
                TL_LOG_WARN("wpd skin check: '%s' remembered weights_agree %d, now %d",
                            mesh != nullptr ? mesh->getName().c_str() : "?", memo.agree ? 1 : 0,
                            memo.agree ? 0 : 1);
            }
        }
        return memo.agree;
    }
    memo.valid = true;
    memo.mesh = mesh;
    memo.mesh_state = mesh_state;
    memo.marked_version = marked_version_;
    memo.materials.resize(subs.size());
    for (size_t i = 0; i < subs.size(); ++i) memo.materials[i] = subs[i]->getMaterial().get();
    memo.agree = weights_agree(entity);
    return memo.agree;
}
#endif

bool GpuSkinning::hand_over(Ogre::Entity* entity) {
""")

put(GS, """    const ShaderScheme scheme;
    size_t on_gpu = 0;
""", """    const ShaderScheme scheme;
#if defined(TL_PLATFORM_ARKOS)
    ++steps_;
#endif
    size_t on_gpu = 0;
""")

put(GS, """            intact = intact && weights_agree(entity);
""", """#if defined(TL_PLATFORM_ARKOS)
            intact = intact && weights_agree_memo(entity);
#else
            intact = intact && weights_agree(entity);
#endif
""")

put(GS, """    skinned_ = skinned;
    on_gpu_ = on_gpu;
""", """#if defined(TL_PLATFORM_ARKOS)
    for (auto it = agree_memo_.begin(); it != agree_memo_.end();) {
        if (it->second.seen != steps_) {
            it = agree_memo_.erase(it);
        } else {
            ++it;
        }
    }
#endif
    skinned_ = skinned;
    on_gpu_ = on_gpu;
""")
