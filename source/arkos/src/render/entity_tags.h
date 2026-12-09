// PORT (ArkOS speed, wpd round 3, part "r3tags"): the render side's per-entity state as one typed
// struct, held in the KEYLESS slot of the entity's Ogre::UserObjectBindings (no map, no string
// compare), in place of the string-keyed entries ("tl/opacity_value", "tl/opacity",
// "tl/outline_hidden", "tl_render_behind", "tl/gpu_skinning*") the desktop build keeps.
//
// Nothing else uses an entity's keyless slot (OGRE's Entity/SubEntity code, ParticleUniverse and
// the game were checked), and Entity::clone() does not copy bindings. The struct dies with its
// entity, so an entity made again at a freed address starts with no tags: what keeps the unit
// light cache exact. Main thread only. Chosen once a run (TL_WPD_OFF=r3tags keeps the string keys).
#pragma once

#if defined(TL_PLATFORM_ARKOS)
#include <OgrePrerequisites.h>

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>

namespace tl::render {

struct EntityTags {
    // unit_opacity.cpp: set_entity_opacity() / entity_opacity() ("tl/opacity_value").
    float opacity = 1.0f;
    bool has_opacity = false;
    // set_entity_light() / entity_outline_hidden() ("tl/outline_hidden").
    bool outline_hidden = false;
    bool has_outline = false;
    // renderer_effects.cpp: set_render_behind() / render_behind_of() ("tl_render_behind"), a
    // RenderBehind; null when never set.
    std::shared_ptr<void> render_behind;
    // unit_opacity.cpp's Faded ("tl/opacity"); null when never set.
    std::shared_ptr<void> fade;
    // gpu_skinning.cpp: the signatures kTriedKey, kHandedKey, kNotedKey held.
    std::uint64_t skin_tried = 0;
    std::uint64_t skin_handed = 0;
    std::uint64_t skin_noted = 0;
    bool has_skin_tried = false;
    bool has_skin_handed = false;
    bool has_skin_noted = false;
    // Part "light": what set_entity_light() last wrote to every sub-entity's
    // kRunicLightScaleParam, and what the entity was then.
    bool has_light = false;
    float light_scale = 0.0f;
    std::size_t light_subs = 0;
    const void* light_mesh = nullptr;
    std::size_t light_mesh_state = 0;
    std::uint32_t light_written = 0;  ///< the light frame of the last write (the 30-frame net)
    // Part "light": update_unit_lights()' unit radius, for the unit of this name.
    bool has_radius = false;
    float radius = 0.0f;
    std::string radius_unit;
};

/// Part "r3tags" (read once, logged at first use).
bool entity_tags_on();
/// The entity's tags; null when it has none yet (or with r3tags off).
EntityTags* entity_tags(const Ogre::Entity* entity);
/// The entity's tags, made on first use. Only with entity_tags_on().
EntityTags& entity_tags_make(Ogre::Entity* entity);

}  // namespace tl::render
#endif
