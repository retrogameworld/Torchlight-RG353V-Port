// PORT: the skinned units' poses for the coming frame, worked out on the job pool before OGRE
// draws it (core/job_pool.h). OGRE works a pose out lazily, as it puts an entity in the render
// queue, one after another on the game's thread; this does the same work first, in parallel, and
// OGRE's own call finds the bones current for the frame and skips it. What it leaves alone, OGRE
// still poses as before: an entity off the camera, or sharing its skeleton. Only the bones are
// worked out here; a CPU blend and vertex animation, which write GL buffers, stay in OGRE's pass.
// The workers start as the frame does and the game's thread goes on to step the particle
// systems, which read no skeleton; it joins them before the scene graph is brought up to date
// (finish_poses()), the first thing of the frame that reads a bone's tag point.
#include "core/job_pool.h"
#include "render/renderer_impl.h"
#include "render/skinned_entities.h"

#include <functional>
#include <memory>

#include <OgreAnimation.h>
#include <OgreAnimationState.h>
#include <OgreEntity.h>
#include <OgreFrameListener.h>
#include <OgreRoot.h>
#include <OgreSceneManager.h>
#include <OgreSkeletonInstance.h>

#if defined(TL_PLATFORM_ARKOS)
#include "core/log.h"
#include "core/wpc_r5_switch.h"
#include "core/wpd_r4_governor.h"

#include <chrono>
#include <cstdint>

#include <OgreCamera.h>
#include <OgreSceneNode.h>
#endif

namespace tl::render {

namespace {

/// Whether `entity` is one this pass may pose off the game's thread: its own skeleton instance
/// (two entities sharing one would pose it twice at once), and changed since its last pose.
/// Not `isHardwareAnimationEnabled`: asked before the frame, it answers for a material whose
/// shaders are not made yet, and OGRE keeps that answer - the entity would be skinned on the CPU.
bool posable(Ogre::Entity* entity) {
    if (!entity->hasSkeleton() || !entity->isInScene() || !entity->isVisible()) return false;
    if (entity->sharesSkeletonInstance()) return false;
    return entity->_isAnimationDirty();
}

/// Joins the workers at the first graph update of a frame, and at the frame's end for one
/// that had none.
struct PoseJoin final : Ogre::SceneManager::Listener, Ogre::FrameListener {
    std::function<void()> join;
    void preUpdateSceneGraph(Ogre::SceneManager*, Ogre::Camera*) override { join(); }
    bool frameRenderingQueued(const Ogre::FrameEvent&) override {
        join();
        return true;
    }
};

#if defined(TL_PLATFORM_ARKOS)
// PORT (ArkOS, wpc r5pose): half-rate skeletal poses for units away from the hero while the
// frame-budget governor is engaged (core/wpd_r4_governor.h level >= 1; core/wpc_r5_switch.h).
//
// The mechanism is OGRE's own per-entity switch, Entity::setSkipAnimationStateUpdate(): with it
// set, Entity::cacheBoneMatrices() leaves out SkeletonInstance::setAnimationState() - the reset to
// the binding pose, every track's keyframe interpolation and the bone hierarchy's update - and
// refreshes the bone matrices from the skeleton's bones as they stand, i.e. the pose worked out
// on the entity's last full frame. Nothing else changes: the animation states' times (which the
// game reads for hit frames, particle keys, swings and the ends of animations) are written and
// advanced exactly as before, the entity's node moves every frame and the bone world matrices,
// tag points and GPU skinning follow it, so a held unit glides at 30 fps in its last pose.
//
// The decision is made for each unit (the node right under the scene's root that carries the
// body, its worn pieces and what hangs off its bones), so the pieces of one unit never show
// different frames. Full rate always: the hero and its node's subtree, the pet's, the
// highlighted unit, a unit near the hero, a unit whose enabled animations changed since the last
// frame or whose non-looping animation went back (an attack started or restarted), one playing a
// non-looping animation shorter than TL_WPC_SHORT, one with manually controlled bones (a corpse's
// pose) or a shared skeleton, a unit met for the first time or not in the camera last frame (its
// skeleton may hold no recent pose), and everything at level 0. A far unit poses every 2nd frame
// (level 3, farther than TL_WPC_FAR3B: every 3rd), staggered by a phase given when first met.

using PoseGroup = PosePass::HoldGroup;

std::uint64_t mix_pointer(const void* p) {
    std::uint64_t x = static_cast<std::uint64_t>(reinterpret_cast<std::uintptr_t>(p));
    x ^= x >> 33;
    x *= 0xff51afd7ed558ccdULL;
    x ^= x >> 33;
    x *= 0xc4ceb9fe1a85ec53ULL;
    x ^= x >> 33;
    return x;
}

/// Clears the flag on every entity this pass set it on, and forgets the units. The scene the
/// flags were set in may be gone (a level unloaded): its entities went with it.
void release_holds(PosePass& pass, const Ogre::SceneManager* scene) {
    const Ogre::SceneManager* where = pass.flagged != 0 ? pass.flagged_scene : nullptr;
    if (where != nullptr && where != scene) {
        bool alive = false;
        for (const auto& entry : Ogre::Root::getSingleton().getSceneManagers()) {
            if (entry.second == where) alive = true;
        }
        if (!alive) where = nullptr;
    }
    if (where != nullptr) {
        for (Ogre::Entity* entity : skinned_entities().of(where)) {
            if (entity->getSkipAnimationStateUpdate()) entity->setSkipAnimationStateUpdate(false);
        }
    }
    pass.flagged = 0;
    pass.flagged_scene = nullptr;
    pass.hold_members.clear();
    pass.hold_groups.clear();
    pass.engaged = false;
}

void log_holds(PosePass& pass, int level) {
    const long long now = std::chrono::duration_cast<std::chrono::nanoseconds>(
                              std::chrono::steady_clock::now().time_since_epoch())
                              .count();
    if (pass.log_start_ns == 0) pass.log_start_ns = now;
    ++pass.log_frames;
    pass.log_levels += static_cast<unsigned long long>(level);
    if (now - pass.log_start_ns < 5000000000LL) return;
    const double engaged = static_cast<double>(pass.log_engaged);
    TL_LOG_INFO("wpc r5pose: %llu frames, %.0f%% engaged (mean level %.2f); per engaged frame "
                "%.1f poses held, %.1f at full rate",
                pass.log_frames, 100.0 * engaged / static_cast<double>(pass.log_frames),
                static_cast<double>(pass.log_levels) / static_cast<double>(pass.log_frames),
                engaged > 0.0 ? static_cast<double>(pass.log_held) / engaged : 0.0,
                engaged > 0.0 ? static_cast<double>(pass.log_full) / engaged : 0.0);
    pass.log_frames = pass.log_engaged = pass.log_held = pass.log_full = pass.log_levels = 0;
    pass.log_start_ns = now;
}

/// Once per frame, before the poses are handed out (and before OGRE's own lazy poses).
void decide_holds(PosePass& pass, Ogre::SceneManager* scene, Ogre::Camera* camera,
                  Ogre::SceneNode* hero, const Ogre::SceneNode* pet,
                  const Ogre::Entity* highlighted) {
    static const bool on = tl::core::wpc_r5_pose();
    static const bool log = tl::core::wpc_r5_log();
    const int level = on ? tl::core::wpd_r4_level() : 0;
    if (log) log_holds(pass, level);
    if (level <= 0 || level > 3 || scene == nullptr || camera == nullptr || hero == nullptr) {
        // The one test a frame costs at level 0 once released.
        if (pass.engaged) release_holds(pass, scene);
        return;
    }
    if (pass.engaged && pass.flagged_scene != nullptr && pass.flagged_scene != scene) {
        release_holds(pass, scene);
    }
    if (!pass.engaged) {
        // A gap: no unit counts as seen (or in view) on the frame before this one.
        pass.hold_frame += 2;
        pass.engaged = true;
    }
    unsigned frame = ++pass.hold_frame;
    if (frame < 2) frame = pass.hold_frame = 2;  // 0 = never seen, and frame - 1 must not be 0

    const tl::core::WpcR5Dist& dist = tl::core::wpc_r5_dist();
    const Ogre::SceneNode* root = scene->getRootSceneNode();

    // 1. Every listed entity: its unit, what its animations are doing now.
    pass.hold_members.clear();
    for (Ogre::Entity* entity : skinned_entities().of(scene)) {
        Ogre::SceneNode* node = entity->hasSkeleton() && entity->isInScene() && entity->isVisible()
                                    ? entity->getParentSceneNode()
                                    : nullptr;
        if (node == nullptr) {
            if (entity->getSkipAnimationStateUpdate()) entity->setSkipAnimationStateUpdate(false);
            continue;
        }
        bool pin = false;
        for (Ogre::SceneNode* up = node->getParentSceneNode(); up != nullptr && up != root;
             up = node->getParentSceneNode()) {
            if (node == hero || node == pet) pin = true;
            node = up;
        }
        if (node == hero || node == pet) pin = true;
        PoseGroup& group = pass.hold_groups[node];
        if (group.seen != frame) {
            if (group.seen == 0) group.phase = pass.next_phase++;
            group.cont = group.seen + 1 == frame && group.first == entity;
            group.first = entity;
            group.vis_last = group.cont && group.vis;
            group.vis = false;
            group.seen = frame;
            group.sig = 0;
            group.once = 0.0f;
            group.pin = false;
        }
        if (pin || entity == highlighted || entity->sharesSkeletonInstance() ||
            entity->getSkeleton()->hasManualBones()) {
            group.pin = true;
        }
        if (const Ogre::AnimationStateSet* states = entity->getAllAnimationStates()) {
            for (const Ogre::AnimationState* state : states->getEnabledAnimationStates()) {
                group.sig += mix_pointer(state);
                if (!state->getLoop()) {
                    group.once += state->getTimePosition();
                    if (state->getLength() < dist.short_len) group.pin = true;
                }
            }
        }
        pass.hold_members.emplace_back(entity, &group);
    }

    // 2. Each unit's decision (made at its first member), then every member's flag.
    const Ogre::Vector3 at = hero->_getDerivedPosition();
    const float half2 = dist.half2[level];
    const float third2 = level == 3 ? dist.third2 : -1.0f;
    unsigned flagged = 0;
    for (const auto& [entity, group] : pass.hold_members) {
        if (group->decided != frame) {
            group->decided = frame;
            const bool forced = group->pin || !group->cont || group->sig != group->sig_prev ||
                                group->once + 1e-4f < group->once_prev;
            group->sig_prev = group->sig;
            group->once_prev = group->once;
            group->hold = false;
            Ogre::SceneNode* node = entity->getParentSceneNode();
            if (!group->pin && node != nullptr) {
                const Ogre::Vector3 d = node->_getDerivedPosition() - at;
                const float d2 = d.x * d.x + d.z * d.z;
                const unsigned every = third2 >= 0.0f && d2 > third2 ? 3u : d2 > half2 ? 2u : 1u;
                if (every > 1) {
                    // In the camera now: next frame may show this frame's pose.
                    node->_getFullTransform();
                    group->vis = camera->isVisible(entity->getWorldBoundingBox(true));
                    group->hold = !forced && group->vis_last && (frame + group->phase) % every != 0;
                }
            }
        }
        const bool hold = group->hold;
        if (entity->getSkipAnimationStateUpdate() != hold) entity->setSkipAnimationStateUpdate(hold);
        if (hold) ++flagged;
    }
    const unsigned long long members = pass.hold_members.size();
    pass.held += flagged;
    pass.full += members - flagged;
    if (log) {
        ++pass.log_engaged;
        pass.log_held += flagged;
        pass.log_full += members - flagged;
    }
    pass.flagged = flagged;
    pass.flagged_scene = scene;

    // 3. Now and then: forget the units no longer met (their nodes may be gone).
    if ((frame & 63u) == 0) {
        for (auto it = pass.hold_groups.begin(); it != pass.hold_groups.end();) {
            if (it->second.seen != frame) {
                it = pass.hold_groups.erase(it);
            } else {
                ++it;
            }
        }
    }
}
#endif

}  // namespace

void Renderer::Impl::install_pose_join() {
    if (pose_pass.joiner == nullptr) {
        auto made = std::make_shared<PoseJoin>();
        made->join = [this] { finish_poses(); };
        root->addFrameListener(made.get());
        pose_pass.joiner = made;
    }
    scene->addListener(static_cast<PoseJoin*>(pose_pass.joiner.get()));
}

void Renderer::Impl::evaluate_poses() {
    tl::core::JobPool& pool = tl::core::job_pool();
#if defined(TL_PLATFORM_ARKOS)
    // PORT (ArkOS, wpc r5pose): the holds are decided also with no workers, so OGRE's lazy
    // poses follow the same flags; with workers, after the last frame's are joined (no worker
    // may be inside cacheBoneMatrices while a flag changes) and timed with the hand-out.
    static const bool holds = tl::core::wpc_r5_pose();
    if (pool.workers() == 0 || scene == nullptr || camera == nullptr) {
        if (holds) decide_holds(pose_pass, scene, camera, subject_node, pet_node, pad_highlighted);
        return;
    }
    finish_poses();
    const unsigned long long started = frame_phases.now();
    if (holds) decide_holds(pose_pass, scene, camera, subject_node, pet_node, pad_highlighted);
#else
    if (pool.workers() == 0 || scene == nullptr || camera == nullptr) return;
    finish_poses();
    const unsigned long long started = frame_phases.now();
#endif

    pose_pass.jobs.clear();
    for (Ogre::Entity* entity : skinned_entities().of(scene)) {
        if (!posable(entity)) continue;
        // What the workers read and must not bring up to date themselves, done here: the
        // entity's node, whose transform the tag points on its bones combine with, and each
        // playing animation's keyframe index, which OGRE builds on first use and shares
        // between every entity of the skeleton.
        Ogre::SceneNode* node = entity->getParentSceneNode();
        if (node == nullptr) continue;
        node->_getDerivedPosition();
        node->_getFullTransform();
        if (!camera->isVisible(entity->getWorldBoundingBox(true))) continue;
#if defined(TL_PLATFORM_ARKOS)
        // A held pose (wpc r5pose) applies no animation: no keyframe index is read.
        if (entity->getSkipAnimationStateUpdate()) {
            pose_pass.jobs.push_back(entity);
            continue;
        }
#endif
        Ogre::SkeletonInstance* skeleton = entity->getSkeleton();
        for (Ogre::AnimationState* state :
             entity->getAllAnimationStates()->getEnabledAnimationStates()) {
            if (Ogre::Animation* animation =
                    skeleton->_getAnimationImpl(state->getAnimationName())) {
                animation->_getTimeIndex(state->getTimePosition());
            }
        }
        pose_pass.jobs.push_back(entity);
    }

    pool.start(pose_pass.jobs.size(), 4, [this](size_t begin, size_t end) {
        for (size_t i = begin; i < end; ++i) pose_pass.jobs[i]->_cacheBoneMatricesForFrame();
    });
    pose_pass.posed += pose_pass.jobs.size();
    pose_pass.prep_us += frame_phases.now() - started;
}

void Renderer::Impl::finish_poses() {
    const unsigned long long started = frame_phases.now();
    tl::core::job_pool().finish();
    const unsigned long long spent = frame_phases.now() - started;
    pose_pass.join_us += spent;
    // Not the particle step's time: its phase is timed from the frame's start.
    frame_phases.frame_start += spent;
}

}  // namespace tl::render
