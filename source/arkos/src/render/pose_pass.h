// PORT: what the pose pass keeps between its calls (renderer_poses.cpp).
#pragma once

#include <memory>
#include <vector>
#if defined(TL_PLATFORM_ARKOS)
#include <cstdint>
#include <unordered_map>
#include <utility>
#endif

namespace Ogre {
class Entity;
#if defined(TL_PLATFORM_ARKOS)
class SceneManager;
class SceneNode;
#endif
}

namespace tl::render {

struct PosePass {
    std::vector<Ogre::Entity*> jobs;
    /// Since the last timing window: the entities posed, and the game thread's microseconds
    /// handing them out and joining the workers.
    unsigned long long posed = 0;
    unsigned long long prep_us = 0;
    unsigned long long join_us = 0;
    /// The listener that joins the workers before the scene's graph is brought up to date.
    std::shared_ptr<void> joiner;

#if defined(TL_PLATFORM_ARKOS)
    /// PORT (ArkOS, wpc r5pose): since the last timing window, while the governor was engaged:
    /// skinned entities that showed their previous pose (held) and that were posed at full rate.
    unsigned long long held = 0;
    unsigned long long full = 0;

    /// One unit: the entities on one node right under the scene's root (the body, its worn
    /// pieces and what hangs off its bones), decided together so they never show different
    /// frames of one animation.
    struct HoldGroup {
        unsigned seen = 0;         ///< the engaged frame it was last met
        unsigned decided = 0;      ///< the engaged frame its decision was made
        unsigned phase = 0;        ///< stable stagger, given when first met
        std::uint64_t sig = 0;     ///< this frame: the enabled animation states
        std::uint64_t sig_prev = ~std::uint64_t{0};
        float once = 0.0f;         ///< this frame: summed time of the non-looping states
        float once_prev = 0.0f;
        const Ogre::Entity* first = nullptr;  ///< its first member last met
        bool cont = false;         ///< met on the engaged frame before, with the same first member
        bool vis = false;          ///< this frame: in the camera (asked only of a far unit)
        bool vis_last = false;     ///< in the camera on the frame before
        bool pin = false;          ///< this frame: full rate whatever the distance
        bool hold = false;         ///< the decision
    };
    std::unordered_map<const Ogre::SceneNode*, HoldGroup> hold_groups;
    std::vector<std::pair<Ogre::Entity*, HoldGroup*>> hold_members;
    /// Entities whose OGRE flag (Entity::setSkipAnimationStateUpdate) this pass set, after its
    /// last walk, and the scene they are in. 0 at governor level 0 once released.
    unsigned flagged = 0;
    bool engaged = false;
    const Ogre::SceneManager* flagged_scene = nullptr;
    unsigned hold_frame = 0;
    unsigned next_phase = 0;
    /// TL_WPC_LOG's own window (not reset by reset()).
    unsigned long long log_held = 0, log_full = 0, log_frames = 0, log_engaged = 0;
    unsigned long long log_levels = 0;
    long long log_start_ns = 0;
#endif

    void reset() {
        posed = prep_us = join_us = 0;
#if defined(TL_PLATFORM_ARKOS)
        held = full = 0;
#endif
    }
};

}  // namespace tl::render
