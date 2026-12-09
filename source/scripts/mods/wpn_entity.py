"""wpd round 3: render-side per-entity state (ArkOS speed).

Parts (TL_WPD_OFF=<comma list>; "1"/"all" all off; "r3" this round's parts off):
  r3tags  typed EntityTags in the entity's keyless UserObjectBindings slot, in place of the
          string-keyed entries (opacity, fade, outline flag, render-behind, GPU skinning marks)
  light   set_entity_light() writes kRunicLightScaleParam only when the entity's tags say it holds
          another value (exact; default ON, replaces round 2's address-keyed LightMemos); the unit
          radius kept in the tags by unit name
  r3skin  GpuSkinning::step() skips its walk while OGRE's change epoch (OgreTlEpoch.h), the skinned
          set, marked_, round_ and the on/off state stand still since a full walk that changed nothing
TL_WPD_CHECK=1 verifies each against the old path.
"""
from _modlib import ROOT
from _modlib import edit as _edit


def edit(rel, old, new):
    """_modlib's edit, also idempotent where `new` keeps `old` inside it."""
    if new in (ROOT / rel).read_text(encoding="utf-8"):
        return
    _edit(rel, old, new)


def add(rel, anchor, addition, before=False):
    """Inserts `addition` after (or before) `anchor`, which must occur once; idempotent."""
    text = (ROOT / rel).read_text(encoding="utf-8")
    new = addition + anchor if before else anchor + addition
    if new in text:
        return
    edit(rel, anchor, new)


def replace_between(rel, start, end, new):
    """Replaces from `start` through `end` (each found once, `end` after `start`) by `new`."""
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    if new in text:
        return
    if text.count(start) != 1:
        raise SystemExit(f"wpd.py: {rel}: expected 1 of {start!r}, found {text.count(start)}")
    a = text.index(start)
    b = text.find(end, a)
    if b < 0 or text.count(end, a) != 1:
        raise SystemExit(f"wpd.py: {rel}: expected 1 of {end!r} after the start")
    path.write_text(text[:a] + new + text[b + len(end):], encoding="utf-8")


ARK = "#if defined(OGRE_EGL_ARKOS)\n"
BUMP = ARK + "        _tlBumpEpoch();  // Torchlight (RG353V, wpd r3skin)\n#endif\n"
OGRE = "external/ogre/OgreMain/"

# ---------------------------------------------------------------------------------------------
# OGRE: the change epoch (part r3skin).
# ---------------------------------------------------------------------------------------------
for rel in ("src/OgreMaterial.cpp", "src/OgreTechnique.cpp", "src/OgrePass.cpp",
            "src/OgreSubEntity.cpp", "src/OgreEntity.cpp"):
    edit(OGRE + rel, '#include "OgreStableHeaders.h"\n',
         '#include "OgreStableHeaders.h"  // (wpd)\n#include "OgreTlEpoch.h"\n')

add(OGRE + "src/OgreMaterial.cpp", "namespace Ogre {\n",
    ARK + "    unsigned long gTlEpoch = 0;  // Torchlight (RG353V, wpd r3skin): OgreTlEpoch.h\n#endif\n")
add(OGRE + "src/OgreMaterial.cpp", "    void Material::loadImpl(void)\n    {\n", BUMP)
add(OGRE + "src/OgreMaterial.cpp", "    void Material::unloadImpl(void)\n    {\n", BUMP)
add(OGRE + "src/OgreMaterial.cpp",
    "    void Material::insertSupportedTechnique(Technique* t)\n    {\n", BUMP)
add(OGRE + "src/OgreMaterial.cpp", "    void Material::clearBestTechniqueList(void)\n    {\n", BUMP)
add(OGRE + "src/OgreMaterial.cpp", "    void Material::_notifyNeedsRecompile(void)\n    {\n", BUMP)

add(OGRE + "src/OgreTechnique.cpp", "    Pass* Technique::createPass(void)\n    {\n", BUMP)
add(OGRE + "src/OgreTechnique.cpp", "    void Technique::removePass(unsigned short index)\n    {\n", BUMP)
add(OGRE + "src/OgreTechnique.cpp", "    void Technique::removeAllPasses(void)\n    {\n", BUMP)
add(OGRE + "src/OgreTechnique.cpp",
    "        // don't move the pass if source == destination\n"
    "        if (sourceIndex == destinationIndex) return true;\n", BUMP)
add(OGRE + "src/OgreTechnique.cpp",
    "    Technique& Technique::operator=(const Technique& rhs)\n    {\n", BUMP)

# Every program change of a pass (setGpuProgram and friends, operator=, queueForDeletion) ends in
# wpe's mask update.
add(OGRE + "src/OgrePass.cpp", "    void Pass::_tlUpdateProgramMask(void)\n    {\n",
    "        _tlBumpEpoch();  // Torchlight (RG353V, wpd r3skin)\n")

add(OGRE + "src/OgreSubEntity.cpp",
    "    void SubEntity::setMaterial( const MaterialPtr& material )\n    {\n",
    ARK + "        // Torchlight (RG353V, wpd r3skin): the same material again changes nothing.\n"
    "        if (mMaterialPtr != material || !material)\n            _tlBumpEpoch();\n#endif\n")

add(OGRE + "src/OgreEntity.cpp",
    "    void Entity::_initialise(bool forceReinitialise)\n    {\n", BUMP)
add(OGRE + "src/OgreEntity.cpp",
    "    void Entity::_deinitialise(void)\n    {\n        if (!mInitialised)\n            return;\n", BUMP)

# Entity::isHardwareAnimationEnabled() answers from a per-scheme cache that any setMaterial() (even
# the same material again) clears: a material changed earlier can then give another answer with no
# setMaterial of a new material. The dropped answers are kept; a recomputed answer that differs from
# the last one for its scheme (or is the first for it) bumps the epoch, so the verdicts step() reads
# never change behind a skipped walk.
add(OGRE + "include/OgreEntity.h", "        SchemeHardwareAnimMap mSchemeHardwareAnim;\n",
    ARK + "        /// Torchlight (RG353V, wpd r3skin): the last answer computed for each scheme.\n"
    "        SchemeHardwareAnimMap mTlPrevHardwareAnim;\n#endif\n")
add(OGRE + "src/OgreEntity.cpp",
    "        bool ret = calcVertexProcessing();\n        mSchemeHardwareAnim.emplace_back(schemeIndex, ret);\n",
    ARK +
    "        {\n"
    "            // Torchlight (RG353V, wpd r3skin): a new or different answer bumps the epoch.\n"
    "            bool tlSame = false;\n"
    "            bool tlFound = false;\n"
    "            for (auto& p : mTlPrevHardwareAnim)\n"
    "            {\n"
    "                if (p.first == schemeIndex)\n"
    "                {\n"
    "                    tlSame = p.second == ret;\n"
    "                    p.second = ret;\n"
    "                    tlFound = true;\n"
    "                    break;\n"
    "                }\n"
    "            }\n"
    "            if (!tlFound)\n"
    "                mTlPrevHardwareAnim.emplace_back(schemeIndex, ret);\n"
    "            if (!tlSame)\n"
    "                _tlBumpEpoch();\n"
    "        }\n"
    "#endif\n")

edit(OGRE + "include/OgreGpuProgram.h", '#include "OgreGpuProgramParams.h"\n',
     '#include "OgreGpuProgramParams.h"  // (wpd)\n#include "OgreTlEpoch.h"\n')
edit(OGRE + "include/OgreGpuProgram.h",
     "    virtual void setSkeletalAnimationIncluded(bool included) { mSkeletalAnimation = included; }\n",
     "#if defined(OGRE_EGL_ARKOS)\n"
     "    // Torchlight (RG353V, wpd r3skin): a change bumps the epoch.\n"
     "    virtual void setSkeletalAnimationIncluded(bool included)\n"
     "    {\n"
     "        if (mSkeletalAnimation != included)\n"
     "            _tlBumpEpoch();\n"
     "        mSkeletalAnimation = included;\n"
     "    }\n"
     "#else\n"
     "    virtual void setSkeletalAnimationIncluded(bool included) { mSkeletalAnimation = included; }\n"
     "#endif\n")

# ---------------------------------------------------------------------------------------------
# unit_opacity.h / .cpp: switches, the tags' home, opacity/fade/outline through the tags, the
# exact light cache.
# ---------------------------------------------------------------------------------------------
UH = "src/render/unit_opacity.h"
edit(UH,
     '/// PORT (ArkOS speed, wpd round 2): TL_WPD_OFF read as round 1\'s switch: unset = every part on;\n'
     '/// "1" or "all" = all off; "r2" = this round\'s parts ("sweep", "light", "skin") off; otherwise a\n'
     '/// comma list of the parts that are off. Not cached: callers keep the answer in a static.\n',
     '/// PORT (ArkOS speed, wpd rounds 2-3): TL_WPD_OFF read as round 1\'s switch: unset = every part on;\n'
     '/// "1" or "all" = all off; "r2" = round 2\'s parts ("sweep", "light", "skin") off; "r3" = round 3\'s\n'
     '/// ("r3tags", "light", "r3skin") off; otherwise a comma list of the parts that are off. Not\n'
     '/// cached: callers keep the answer in a static.\n')
replace_between(UH,
     "/// Part \"light\" (read once, logged at first use): update_unit_lights() writes a node's light\n",
     "std::uint64_t node_light_signature(const Ogre::SceneNode* node);\n",
     "/// Part \"light\" (wpd round 3, read once, logged at first use): set_entity_light() writes an\n"
     "/// entity's light parameter only when its EntityTags say it holds another value. Needs r3tags.\n"
     "bool wpd_light_enabled();\n"
     "/// Part \"light\": a new frame for the staggered net write (once a frame, before the lights).\n"
     "void wpd_light_frame();\n"
     "/// TL_WPD_CHECK counts of part \"light\" since the last call: entities written, skipped, and\n"
     "/// skipped while some sub-entity held another value (must stay 0). Resets them.\n"
     "void wpd_light_counts(unsigned long& written, unsigned long& skipped, unsigned long& mismatched);\n")

UC = "src/render/unit_opacity.cpp"
edit(UC, '#include <cstdlib>\n\n#include "core/log.h"\n#endif\n',
     '#include <cstdlib>\n\n#include "core/log.h"\n#include "render/entity_tags.h"\n#endif\n')

# set_entity_opacity: the opacity and the fade record through the tags.
edit(UC,
     "    Ogre::UserObjectBindings& tags = entity->getUserObjectBindings();\n"
     "    // Each record keeps the opacity as given (`+0x134`, what the shadow pass\n"
     "    // and the render-behind test read)...\n"
     "    tags.setUserAny(kOpacityKey, Ogre::Any(raw_opacity));\n",
     "    Ogre::UserObjectBindings& tags = entity->getUserObjectBindings();\n"
     "    // Each record keeps the opacity as given (`+0x134`, what the shadow pass\n"
     "    // and the render-behind test read)...\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // PORT (ArkOS speed, wpd r3tags): in the entity's typed tags.\n"
     "    EntityTags* typed = entity_tags_on() ? &entity_tags_make(entity) : nullptr;\n"
     "    if (typed != nullptr) {\n"
     "        typed->opacity = raw_opacity;\n"
     "        typed->has_opacity = true;\n"
     "    } else {\n"
     "        tags.setUserAny(kOpacityKey, Ogre::Any(raw_opacity));\n"
     "    }\n"
     "#else\n"
     "    tags.setUserAny(kOpacityKey, Ogre::Any(raw_opacity));\n"
     "#endif\n")
edit(UC,
     "    const Ogre::Any& held = tags.getUserAny(kFadeKey);\n"
     "    std::shared_ptr<Faded> faded =\n"
     "        held.has_value() ? Ogre::any_cast<std::shared_ptr<Faded>>(held) : nullptr;\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    std::shared_ptr<Faded> faded;\n"
     "    if (typed != nullptr) {\n"
     "        faded = std::static_pointer_cast<Faded>(typed->fade);\n"
     "    } else {\n"
     "        const Ogre::Any& held = tags.getUserAny(kFadeKey);\n"
     "        if (held.has_value()) faded = Ogre::any_cast<std::shared_ptr<Faded>>(held);\n"
     "    }\n"
     "#else\n"
     "    const Ogre::Any& held = tags.getUserAny(kFadeKey);\n"
     "    std::shared_ptr<Faded> faded =\n"
     "        held.has_value() ? Ogre::any_cast<std::shared_ptr<Faded>>(held) : nullptr;\n"
     "#endif\n")
edit(UC,
     "        faded = std::make_shared<Faded>();\n"
     "        tags.setUserAny(kFadeKey, Ogre::Any(faded));\n",
     "        faded = std::make_shared<Faded>();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        if (typed != nullptr) {\n"
     "            typed->fade = faded;\n"
     "        } else {\n"
     "            tags.setUserAny(kFadeKey, Ogre::Any(faded));\n"
     "        }\n"
     "#else\n"
     "        tags.setUserAny(kFadeKey, Ogre::Any(faded));\n"
     "#endif\n")

edit(UC,
     '        if (token == "1" || token == "all" || token == "r2" || token == name) return false;\n',
     '        // Round 3\'s parts; "light" moved to round 3 and is still off with "r2" too.\n'
     '        const bool r3 = name == "r3tags" || name == "light" || name == "r3skin";\n'
     '        if (token == "1" || token == "all" || token == name) return false;\n'
     '        if (token == "r2" && (!r3 || name == "light")) return false;\n'
     '        if (token == "r3" && r3) return false;\n')

# wpd_light_enabled (now default ON), the tags' home and the exact light write, in place of
# round 2's opt-in switch and node_light_signature().
replace_between(UC, "bool wpd_light_enabled() {\n", "    return h;\n}\n#endif\n",
r'''bool entity_tags_on() {
    static const bool on = [] {
        const bool enabled = wpd_r2_enabled("r3tags");
        TL_LOG_INFO("wpd r3tags: entity state %s",
                    enabled ? "in typed tags (TL_WPD_OFF=r3tags for the string-keyed bindings)"
                            : "in string-keyed bindings (TL_WPD_OFF)");
        return enabled;
    }();
    return on;
}

EntityTags* entity_tags(const Ogre::Entity* entity) {
    if (!entity_tags_on()) return nullptr;
    const Ogre::Any& any = entity->getUserObjectBindings().getUserAny();
    const auto* held = Ogre::any_cast<std::shared_ptr<EntityTags>>(&any);
    return held != nullptr ? held->get() : nullptr;
}

EntityTags& entity_tags_make(Ogre::Entity* entity) {
    if (EntityTags* held = entity_tags(entity)) return *held;
    auto made = std::make_shared<EntityTags>();
    EntityTags& tags = *made;
    entity->getUserObjectBindings().setUserAny(Ogre::Any(made));
    return tags;
}

bool wpd_light_enabled() {
    static const bool on = [] {
        // PORT (ArkOS speed, wpd round 3): exact (per entity, in its tags), so on by default.
        const bool enabled = wpd_r2_enabled("light") && entity_tags_on();
        TL_LOG_INFO("wpd light: unit lights %s",
                    enabled ? "written only where an entity holds another (TL_WPD_OFF=light to "
                              "write every frame)"
                            : "written every frame (TL_WPD_OFF)");
        return enabled;
    }();
    return on;
}

namespace {
/// Frames after which an entity's light is written again even unchanged: a net (1/30 of the
/// writes), staggered per entity.
constexpr std::uint32_t kLightNetFrames = 30;

struct LightCounts {
    std::uint32_t frame = kLightNetFrames;
    unsigned long written = 0;
    unsigned long skipped = 0;
    unsigned long mismatched = 0;
};

LightCounts g_light;

/// Whether every sub-entity of `entity` holds `scale` as its light (TL_WPD_CHECK).
bool light_held(const Ogre::Entity* entity, float scale) {
    const Ogre::Vector4 value(scale, 0.0f, 0.0f, 0.0f);
    for (size_t i = 0; i < entity->getNumSubEntities(); ++i) {
        const Ogre::SubEntity* sub = entity->getSubEntity(i);
        if (!sub->hasCustomParameter(kRunicLightScaleParam) ||
            !(sub->getCustomParameter(kRunicLightScaleParam) == value)) {
            return false;
        }
    }
    return true;
}

/// set_entity_light()'s parameter writes, skipped when the tags say every sub-entity holds `scale`
/// already. Exact: only set_entity_light() writes kRunicLightScaleParam (nothing removes it); the
/// sub-entities are made again only by Entity::_initialise() (a mesh reload), which the count, the
/// mesh, its state count and sub-entity 0's missing parameter show; and the tags die with the entity.
void write_entity_light(Ogre::Entity* entity, EntityTags& tags, float scale) {
    const size_t subs = entity->getNumSubEntities();
    const Ogre::Mesh* mesh = entity->getMesh().get();
    const size_t mesh_state = mesh != nullptr ? mesh->getStateCount() : 0;
    if (wpd_light_enabled() && tags.has_light && tags.light_scale == scale &&
        tags.light_subs == subs && tags.light_mesh == mesh && tags.light_mesh_state == mesh_state &&
        (subs == 0 || entity->getSubEntity(0)->hasCustomParameter(kRunicLightScaleParam)) &&
        g_light.frame - tags.light_written < kLightNetFrames) {
        if (wpd_r2_check()) {
            ++g_light.skipped;
            if (!light_held(entity, scale)) ++g_light.mismatched;
        }
        return;
    }
    const Ogre::Vector4 value(scale, 0.0f, 0.0f, 0.0f);
    for (size_t i = 0; i < subs; ++i) {
        entity->getSubEntity(i)->setCustomParameter(kRunicLightScaleParam, value);
    }
    // The first write's net comes back staggered by the entity's address, so entities made
    // together (a level's load) are not all written again in one frame.
    tags.light_written =
        tags.has_light ? g_light.frame
                       : g_light.frame - static_cast<std::uint32_t>(
                                             (reinterpret_cast<std::uintptr_t>(entity) >> 4) %
                                             kLightNetFrames);
    tags.has_light = true;
    tags.light_scale = scale;
    tags.light_subs = subs;
    tags.light_mesh = mesh;
    tags.light_mesh_state = mesh_state;
    if (wpd_r2_check()) ++g_light.written;
}
}  // namespace

void wpd_light_frame() { ++g_light.frame; }

void wpd_light_counts(unsigned long& written, unsigned long& skipped, unsigned long& mismatched) {
    written = g_light.written;
    skipped = g_light.skipped;
    mismatched = g_light.mismatched;
    g_light.written = g_light.skipped = g_light.mismatched = 0;
}
#endif
''')

replace_between(UC,
     "    const Ogre::Vector4 value(scale, 0.0f, 0.0f, 0.0f);\n"
     "    for (size_t i = 0; i < entity->getNumSubEntities(); ++i) {\n"
     "        entity->getSubEntity(i)->setCustomParameter(kRunicLightScaleParam, value);\n"
     "    }\n"
     "#if defined(TL_PLATFORM_ARKOS)\n",
     "#else\n"
     "    entity->getUserObjectBindings().setUserAny(kOutlineHiddenKey, Ogre::Any(outline_hidden));\n"
     "#endif\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (entity_tags_on()) {\n"
     "        // PORT (ArkOS speed, wpd r3tags + light): the flag in the typed tags; the light written\n"
     "        // only where it differs (write_entity_light()).\n"
     "        EntityTags& tags = entity_tags_make(entity);\n"
     "        write_entity_light(entity, tags, scale);\n"
     "        tags.outline_hidden = outline_hidden;\n"
     "        tags.has_outline = true;\n"
     "    } else {\n"
     "        const Ogre::Vector4 value(scale, 0.0f, 0.0f, 0.0f);\n"
     "        for (size_t i = 0; i < entity->getNumSubEntities(); ++i) {\n"
     "            entity->getSubEntity(i)->setCustomParameter(kRunicLightScaleParam, value);\n"
     "        }\n"
     "        entity->getUserObjectBindings().setUserAny(kOutlineHiddenKey, Ogre::Any(outline_hidden));\n"
     "    }\n"
     "#else\n"
     "    const Ogre::Vector4 value(scale, 0.0f, 0.0f, 0.0f);\n"
     "    for (size_t i = 0; i < entity->getNumSubEntities(); ++i) {\n"
     "        entity->getSubEntity(i)->setCustomParameter(kRunicLightScaleParam, value);\n"
     "    }\n"
     "    entity->getUserObjectBindings().setUserAny(kOutlineHiddenKey, Ogre::Any(outline_hidden));\n"
     "#endif\n")

edit(UC,
     "bool entity_outline_hidden(const Ogre::Entity* entity) {\n"
     "    if (entity == nullptr) return false;\n",
     "bool entity_outline_hidden(const Ogre::Entity* entity) {\n"
     "    if (entity == nullptr) return false;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (entity_tags_on()) {\n"
     "        const EntityTags* tags = entity_tags(entity);\n"
     "        return tags != nullptr && tags->has_outline && tags->outline_hidden;\n"
     "    }\n"
     "#endif\n")

edit(UC,
     "    const Ogre::Any& held = entity->getUserObjectBindings().getUserAny(kOutlineHiddenKey);\n"
     "    if (!held.has_value() || Ogre::any_cast<bool>(held) != outline_hidden) ++bad;\n",
     "    if (entity_tags_on()) {\n"
     "        const EntityTags* tags = entity_tags(entity);\n"
     "        if (tags == nullptr || !tags->has_outline || tags->outline_hidden != outline_hidden) ++bad;\n"
     "    } else {\n"
     "        const Ogre::Any& held = entity->getUserObjectBindings().getUserAny(kOutlineHiddenKey);\n"
     "        if (!held.has_value() || Ogre::any_cast<bool>(held) != outline_hidden) ++bad;\n"
     "    }\n")

edit(UC,
     "float entity_opacity(const Ogre::Entity* entity) {\n"
     "    if (entity == nullptr) return 1.0f;\n",
     "float entity_opacity(const Ogre::Entity* entity) {\n"
     "    if (entity == nullptr) return 1.0f;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (entity_tags_on()) {\n"
     "        const EntityTags* tags = entity_tags(entity);\n"
     "        return tags != nullptr && tags->has_opacity ? tags->opacity : 1.0f;\n"
     "    }\n"
     "#endif\n")

# ---------------------------------------------------------------------------------------------
# renderer_effects.cpp: the render-behind state through the tags.
# ---------------------------------------------------------------------------------------------
RE = "src/render/renderer_effects.cpp"
edit(RE, '#include "render/renderer_impl.h"\n#include "render/unit_opacity.h"\n',
     '#include "render/renderer_impl.h"\n#include "render/unit_opacity.h"\n'
     '#if defined(TL_PLATFORM_ARKOS)\n#include "render/entity_tags.h"\n#endif\n')
edit(RE,
     "    entity->getUserObjectBindings().setUserAny(kRenderBehindKey,\n"
     "                                               Ogre::Any(RenderBehind{on, hostile}));\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // PORT (ArkOS speed, wpd r3tags): in the entity's typed tags.\n"
     "    if (entity_tags_on()) {\n"
     "        EntityTags& tags = entity_tags_make(entity);\n"
     "        if (tags.render_behind == nullptr) tags.render_behind = std::make_shared<RenderBehind>();\n"
     "        *static_cast<RenderBehind*>(tags.render_behind.get()) = RenderBehind{on, hostile};\n"
     "    } else {\n"
     "        entity->getUserObjectBindings().setUserAny(kRenderBehindKey,\n"
     "                                                   Ogre::Any(RenderBehind{on, hostile}));\n"
     "    }\n"
     "#else\n"
     "    entity->getUserObjectBindings().setUserAny(kRenderBehindKey,\n"
     "                                               Ogre::Any(RenderBehind{on, hostile}));\n"
     "#endif\n")
edit(RE,
     "    if (entity == nullptr) return nullptr;\n"
     "    const Ogre::Any& held = entity->getUserObjectBindings().getUserAny(kRenderBehindKey);\n",
     "    if (entity == nullptr) return nullptr;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (entity_tags_on()) {\n"
     "        const EntityTags* tags = entity_tags(entity);\n"
     "        return tags != nullptr ? static_cast<const RenderBehind*>(tags->render_behind.get())\n"
     "                               : nullptr;\n"
     "    }\n"
     "#endif\n"
     "    const Ogre::Any& held = entity->getUserObjectBindings().getUserAny(kRenderBehindKey);\n")

# ---------------------------------------------------------------------------------------------
# renderer_player.cpp: round 2's address-keyed LightMemos gone; the CHECK report kept; the unit
# radius from the tags.
# ---------------------------------------------------------------------------------------------
RP = "src/render/renderer_player.cpp"
edit(RP, '#include "core/log.h"\n#endif\n\nnamespace tl::render {\n',
     '#include "core/log.h"\n#include "render/entity_tags.h"\n#endif\n\nnamespace tl::render {\n')
replace_between(RP,
     "/// PORT (ArkOS speed, wpd light): what update_unit_lights() last wrote to a node. Keyed by the\n",
     "    memos.applied = memos.skipped = memos.mismatched = 0;\n    memos.report = now;\n}\n",
r'''/// PORT (ArkOS speed, wpd round 3, light): set_node_light() itself skips what an entity holds
/// already (its EntityTags, unit_opacity.cpp); kept here: the TL_WPD_CHECK walk and report.
struct LightReport {
    unsigned long nodes = 0;
    unsigned long node_mismatches = 0;
    unsigned long logged = 0;
    std::chrono::steady_clock::time_point at = std::chrono::steady_clock::now();
};

LightReport& light_report() {
    static LightReport report;
    return report;
}

void apply_unit_light(Ogre::SceneNode* node, float scale, bool outline_hidden) {
    if (node == nullptr) return;
    set_node_light(node, scale, outline_hidden);
    if (!wpd_r2_check() || !wpd_light_enabled()) return;
    // After the walk every entity under the node must hold this light, skipped or written.
    LightReport& report = light_report();
    ++report.nodes;
    const std::size_t bad = node_light_mismatches(node, scale, outline_hidden);
    if (bad > 0) {
        ++report.node_mismatches;
        if (report.logged < 8) {
            ++report.logged;
            TL_LOG_WARN("wpd light check: node %p at scale %.4f outline %d: %zu entit%s hold "
                        "another light",
                        static_cast<const void*>(node), static_cast<double>(scale),
                        outline_hidden ? 1 : 0, bad, bad == 1 ? "y" : "ies");
        }
    }
}

void begin_unit_lights() { wpd_light_frame(); }

void end_unit_lights() {
    if (!wpd_r2_check() || !wpd_light_enabled()) return;
    LightReport& report = light_report();
    const auto now = std::chrono::steady_clock::now();
    if (now - report.at < std::chrono::seconds(5)) return;
    unsigned long written = 0;
    unsigned long skipped = 0;
    unsigned long mismatched = 0;
    wpd_light_counts(written, skipped, mismatched);
    TL_LOG_INFO("wpd light check: %lu entity writes, %lu skipped, %lu skipped holding another "
                "light; %lu nodes, %lu with a mismatch after the walk (5 s)",
                written, skipped, mismatched, report.nodes, report.node_mismatches);
    report.nodes = report.node_mismatches = 0;
    report.at = now;
}
''')
edit(RP,
     "        auto radius = unit_radius_cache.find(name);\n"
     "        if (radius == unit_radius_cache.end()) {\n"
     "            radius = unit_radius_cache.emplace(name, stats_for_unit(name).radius).first;\n"
     "        }\n"
     "        // The pet among them: spawn_unit() made its model.\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        // PORT (ArkOS speed, wpd light): the radius kept in the entity's tags with the unit's\n"
     "        // name (an equality compare, no hash); the map fills it as before.\n"
     "        if (wpd_light_enabled()) {\n"
     "            EntityTags& tags = entity_tags_make(su.entity);\n"
     "            if (!tags.has_radius || tags.radius_unit != name) {\n"
     "                auto radius = unit_radius_cache.find(name);\n"
     "                if (radius == unit_radius_cache.end()) {\n"
     "                    radius = unit_radius_cache.emplace(name, stats_for_unit(name).radius).first;\n"
     "                }\n"
     "                tags.radius_unit = name;\n"
     "                tags.radius = radius->second;\n"
     "                tags.has_radius = true;\n"
     "            }\n"
     "            light_at(su.entity->getParentSceneNode(), tags.radius);\n"
     "            continue;\n"
     "        }\n"
     "#endif\n"
     "        auto radius = unit_radius_cache.find(name);\n"
     "        if (radius == unit_radius_cache.end()) {\n"
     "            radius = unit_radius_cache.emplace(name, stats_for_unit(name).radius).first;\n"
     "        }\n"
     "        // The pet among them: spawn_unit() made its model.\n")

# ---------------------------------------------------------------------------------------------
# skinned_entities: a version that moves whenever the listed view is rebuilt.
# ---------------------------------------------------------------------------------------------
SH = "src/render/skinned_entities.h"
edit(SH, "    const Ogre::String& getType() const override;\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    /// PORT (ArkOS speed, wpd r3skin): changes whenever of() makes its list again (an entity\n"
     "    /// listed or dropped, another scene asked).\n"
     "    std::uint64_t version() const { return version_; }\n"
     "#endif\n"
     "    const Ogre::String& getType() const override;\n")
edit(SH, "    bool view_stale_ = true;\n",
     "    bool view_stale_ = true;\n#if defined(TL_PLATFORM_ARKOS)\n    std::uint64_t version_ = 0;\n#endif\n")
edit(SH, "#include <set>\n", "#include <cstdint>\n#include <set>\n")
edit("src/render/skinned_entities.cpp",
     "        view_scene_ = scene;\n        view_stale_ = false;\n",
     "        view_scene_ = scene;\n        view_stale_ = false;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n        ++version_;\n#endif\n")

# ---------------------------------------------------------------------------------------------
# gpu_skinning: the marks through the tags; step() skipped while nothing it reads moved.
# ---------------------------------------------------------------------------------------------
GH = "src/render/gpu_skinning.h"
edit(GH, "#include <unordered_map>\n#include <vector>\n#endif\n",
     "#include <chrono>\n#include <unordered_map>\n#include <vector>\n#endif\n")
edit(GH, "    unsigned long agree_mismatches_ = 0;\n#endif\n};\n",
     "    unsigned long agree_mismatches_ = 0;\n"
     "    /// PORT (ArkOS speed, wpd r3skin): everything step()'s verdicts can follow: OGRE's change\n"
     "    /// epoch (OgreTlEpoch.h), the skinned list, `marked_`, the round, the on/off state and the\n"
     "    /// active scheme. A walk is skipped when this equals what the last full walk began and\n"
     "    /// ended with, and that walk changed nothing; every 30th step walks anyway.\n"
     "    struct SkipKey {\n"
     "        unsigned long epoch = 0;\n"
     "        std::uint64_t listed = 0;\n"
     "        std::uint64_t marked = 0;\n"
     "        std::uint64_t round = 0;\n"
     "        const Ogre::SceneManager* scene = nullptr;\n"
     "        unsigned short scheme = 0;\n"
     "        bool active = false;\n"
     "        bool wanted = false;\n"
     "        bool operator==(const SkipKey& o) const {\n"
     "            return epoch == o.epoch && listed == o.listed && marked == o.marked &&\n"
     "                   round == o.round && scene == o.scene && scheme == o.scheme &&\n"
     "                   active == o.active && wanted == o.wanted;\n"
     "        }\n"
     "    };\n"
     "    SkipKey skip_key(Ogre::SceneManager* scene, bool wanted) const;\n"
     "    SkipKey skip_key_;\n"
     "    bool skip_valid_ = false;\n"
     "    unsigned frames_since_full_ = 0;\n"
     "    unsigned long skip_steps_ = 0;\n"
     "    unsigned long full_steps_ = 0;\n"
     "    unsigned long epoch_moves_ = 0;\n"
     "    unsigned long skip_mismatches_ = 0;\n"
     "    unsigned long last_epoch_ = 0;\n"
     "    std::chrono::steady_clock::time_point skip_report_ = std::chrono::steady_clock::now();\n"
     "#endif\n};\n")

GC = "src/render/gpu_skinning.cpp"
edit(GC, '#if defined(TL_PLATFORM_ARKOS)\n#include "render/unit_opacity.h"\n#endif\n',
     '#if defined(TL_PLATFORM_ARKOS)\n#include "render/entity_tags.h"\n#include "render/unit_opacity.h"\n'
     '\n#include <OgreTlEpoch.h>\n#endif\n')
add(GC, "/// The suffix of guard()'s copies.\n",
r'''#if defined(TL_PLATFORM_ARKOS)
/// PORT (ArkOS speed, wpd r3tags): the marks kTriedKey, kHandedKey and kNotedKey stand for, in the
/// entity's typed tags (or under those keys with r3tags off), with the same "never set" meaning.
enum class SkinMark { Tried, Handed, Noted };

const Ogre::String& skin_mark_key(SkinMark mark) {
    switch (mark) {
        case SkinMark::Tried: return kTriedKey;
        case SkinMark::Handed: return kHandedKey;
        case SkinMark::Noted: break;
    }
    return kNotedKey;
}

bool skin_mark_is(const Ogre::Entity* entity, SkinMark mark, std::uint64_t now) {
    if (entity_tags_on()) {
        const EntityTags* tags = entity_tags(entity);
        if (tags == nullptr) return false;
        switch (mark) {
            case SkinMark::Tried: return tags->has_skin_tried && tags->skin_tried == now;
            case SkinMark::Handed: return tags->has_skin_handed && tags->skin_handed == now;
            case SkinMark::Noted: break;
        }
        return tags->has_skin_noted && tags->skin_noted == now;
    }
    const Ogre::Any& held = entity->getUserObjectBindings().getUserAny(skin_mark_key(mark));
    return held.has_value() && Ogre::any_cast<std::uint64_t>(held) == now;
}

void skin_mark_set(Ogre::Entity* entity, SkinMark mark, std::uint64_t now) {
    if (!entity_tags_on()) {
        entity->getUserObjectBindings().setUserAny(skin_mark_key(mark), Ogre::Any(now));
        return;
    }
    EntityTags& tags = entity_tags_make(entity);
    switch (mark) {
        case SkinMark::Tried:
            tags.skin_tried = now;
            tags.has_skin_tried = true;
            return;
        case SkinMark::Handed:
            tags.skin_handed = now;
            tags.has_skin_handed = true;
            return;
        case SkinMark::Noted: break;
    }
    tags.skin_noted = now;
    tags.has_skin_noted = true;
}

void skin_marks_erase(Ogre::Entity* entity) {
    if (!entity_tags_on()) {
        entity->getUserObjectBindings().eraseUserAny(kTriedKey);
        entity->getUserObjectBindings().eraseUserAny(kHandedKey);
        entity->getUserObjectBindings().eraseUserAny(kNotedKey);
        return;
    }
    if (EntityTags* tags = entity_tags(entity)) {
        tags->has_skin_tried = tags->has_skin_handed = tags->has_skin_noted = false;
    }
}

/// Part "r3skin" (read once, logged at first use).
bool skip_steps_on() {
    static const bool on = [] {
        const bool enabled = wpd_r2_enabled("r3skin");
        TL_LOG_INFO("wpd r3skin: gpu skinning step %s",
                    enabled ? "skipped while nothing it reads changed (TL_WPD_OFF=r3skin to walk "
                              "every frame)"
                            : "walks every frame (TL_WPD_OFF)");
        return enabled;
    }();
    return on;
}

/// A full walk at least this often, skipped or not.
constexpr unsigned kFullStepFrames = 30;
#endif

''', before=True)

add(GC, "void GpuSkinning::step(Ogre::SceneManager* scene) {\n",
r'''#if defined(TL_PLATFORM_ARKOS)
GpuSkinning::SkipKey GpuSkinning::skip_key(Ogre::SceneManager* scene, bool wanted) const {
    SkipKey key;
    key.epoch = Ogre::_tlEpoch();
    skinned_entities().of(scene);  // the list made now, so its version is this frame's
    key.listed = skinned_entities().version();
    key.marked = marked_version_;
    key.round = round_;
    key.scene = scene;
    key.scheme = Ogre::MaterialManager::getSingleton()._getActiveSchemeIndex();
    key.active = active_;
    key.wanted = wanted;
    return key;
}
#endif

''', before=True)

edit(GC,
     "    const ShaderScheme scheme;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    ++steps_;\n"
     "#endif\n",
     "    const ShaderScheme scheme;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // PORT (ArkOS speed, wpd r3skin): nothing the walk reads has moved since a full walk that\n"
     "    // changed nothing: the same verdicts, so skinned_/on_gpu_ stand. TL_WPD_CHECK walks anyway\n"
     "    // and warns if such a walk would have done anything.\n"
     "    const SkipKey key = skip_key(scene, wanted);\n"
     "    if (key.epoch != last_epoch_) ++epoch_moves_;\n"
     "    last_epoch_ = key.epoch;\n"
     "    const bool may_skip = skip_steps_on() && skip_valid_ && key == skip_key_ &&\n"
     "                          ++frames_since_full_ < kFullStepFrames;\n"
     "    if (may_skip) ++skip_steps_;\n"
     "    if (!may_skip) {\n"
     "        frames_since_full_ = 0;\n"
     "        ++full_steps_;\n"
     "    }\n"
     "    if (may_skip && !wpd_r2_check()) return;\n"
     "    bool wrote = false;\n"
     "    ++steps_;\n"
     "#endif\n")
edit(GC,
     "            if (refit(entity)) ++handed;\n            continue;\n",
     "#if defined(TL_PLATFORM_ARKOS)\n            wrote = true;\n#endif\n"
     "            if (refit(entity)) ++handed;\n            continue;\n")
edit(GC,
     "        Ogre::UserObjectBindings& tags = entity->getUserObjectBindings();\n"
     "        const std::uint64_t now = signature(entity, round_);\n"
     "        const Ogre::Any& tried = tags.getUserAny(kTriedKey);\n"
     "        if (tried.has_value() && Ogre::any_cast<std::uint64_t>(tried) == now) {\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        const std::uint64_t now = signature(entity, round_);\n"
     "        if (skin_mark_is(entity, SkinMark::Tried, now)) {\n"
     "#else\n"
     "        Ogre::UserObjectBindings& tags = entity->getUserObjectBindings();\n"
     "        const std::uint64_t now = signature(entity, round_);\n"
     "        const Ogre::Any& tried = tags.getUserAny(kTriedKey);\n"
     "        if (tried.has_value() && Ogre::any_cast<std::uint64_t>(tried) == now) {\n"
     "#endif\n")
edit(GC,
     "                const Ogre::Any& noted = tags.getUserAny(kNotedKey);\n"
     "                if (noted.has_value() && Ogre::any_cast<std::uint64_t>(noted) == now) continue;\n",
     "                if (skin_mark_is(entity, SkinMark::Noted, now)) continue;\n")
edit(GC,
     "            const Ogre::Any& handed_at = tags.getUserAny(kHandedKey);\n"
     "            if (handed_at.has_value() && Ogre::any_cast<std::uint64_t>(handed_at) == now) {\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "            if (skin_mark_is(entity, SkinMark::Handed, now)) {\n"
     "#else\n"
     "            const Ogre::Any& handed_at = tags.getUserAny(kHandedKey);\n"
     "            if (handed_at.has_value() && Ogre::any_cast<std::uint64_t>(handed_at) == now) {\n"
     "#endif\n")
edit(GC,
     "                if (!wpc_off()) tags.setUserAny(kNotedKey, Ogre::Any(now));\n",
     "                if (!wpc_off()) {\n"
     "                    skin_mark_set(entity, SkinMark::Noted, now);\n"
     "                    wrote = true;\n"
     "                }\n")
edit(GC,
     "        tags.setUserAny(kTriedKey, Ogre::Any(now));\n"
     "        refusal_ = nullptr;\n"
     "        if (hand_over(entity)) {\n"
     "            ++handed;\n"
     "            tags.setUserAny(kHandedKey, Ogre::Any(now));\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        skin_mark_set(entity, SkinMark::Tried, now);\n"
     "        wrote = true;\n"
     "        refusal_ = nullptr;\n"
     "        if (hand_over(entity)) {\n"
     "            ++handed;\n"
     "            skin_mark_set(entity, SkinMark::Handed, now);\n"
     "#else\n"
     "        tags.setUserAny(kTriedKey, Ogre::Any(now));\n"
     "        refusal_ = nullptr;\n"
     "        if (hand_over(entity)) {\n"
     "            ++handed;\n"
     "            tags.setUserAny(kHandedKey, Ogre::Any(now));\n"
     "#endif\n")
edit(GC,
     "    skinned_ = skinned;\n    on_gpu_ = on_gpu;\n    if (handed > 0) {\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    {\n"
     "        // Clean only if the walk changed nothing and nothing moved under it (a technique RTSS\n"
     "        // made while asked, a hand-over's materials): then the next walk would answer the same.\n"
     "        const SkipKey after = skip_key(scene, wanted);\n"
     "        const bool clean = !wrote && handed == 0 && after == key;\n"
     "        if (may_skip && (!clean || skinned != skinned_ || on_gpu != on_gpu_)) {\n"
     "            // TL_WPD_CHECK: a walk the skip would have left out did something.\n"
     "            if (++skip_mismatches_ <= 8) {\n"
     "                TL_LOG_WARN(\"wpd r3skin check: a skipped step would have %s (handed %zu, \"\n"
     "                            \"skinned %zu->%zu, on gpu %zu->%zu)\",\n"
     "                            wrote ? \"written marks\" : \"changed state\", handed, skinned_,\n"
     "                            skinned, on_gpu_, on_gpu);\n"
     "            }\n"
     "        }\n"
     "        skip_valid_ = clean;\n"
     "        skip_key_ = after;\n"
     "        last_epoch_ = after.epoch;\n"
     "        if (wpd_r2_check()) {\n"
     "            const auto now = std::chrono::steady_clock::now();\n"
     "            if (now - skip_report_ >= std::chrono::seconds(5)) {\n"
     "                TL_LOG_INFO(\"wpd r3skin check: %lu full steps, %lu skippable, %lu with a \"\n"
     "                            \"mismatch; epoch moved in %lu steps (5 s)\",\n"
     "                            full_steps_, skip_steps_, skip_mismatches_, epoch_moves_);\n"
     "                full_steps_ = skip_steps_ = epoch_moves_ = 0;\n"
     "                skip_report_ = now;\n"
     "            }\n"
     "        }\n"
     "    }\n"
     "#endif\n"
     "    skinned_ = skinned;\n    on_gpu_ = on_gpu;\n    if (handed > 0) {\n")
edit(GC,
     "    entity->getUserObjectBindings().eraseUserAny(kTriedKey);\n"
     "    entity->getUserObjectBindings().eraseUserAny(kHandedKey);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    entity->getUserObjectBindings().eraseUserAny(kNotedKey);\n"
     "#endif\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    skin_marks_erase(entity);\n"
     "#else\n"
     "    entity->getUserObjectBindings().eraseUserAny(kTriedKey);\n"
     "    entity->getUserObjectBindings().eraseUserAny(kHandedKey);\n"
     "#endif\n")
