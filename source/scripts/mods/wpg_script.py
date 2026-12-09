"""wpc: per-frame engine logic made cheaper with caches whose answers are identical to the scans
they replace (ArkOS only; TL_WPC_OFF=1 takes the old paths).

1. LevelScript: wire_count/has_wires/trigger_count/has_sound_nodes/timelines_playing and the
   spawner list (step_spawners, every machine, every frame) read a per-machine "shape" cache,
   rebuilt only when objects_ changes (a version bumped at every insert/erase of objects_ and at
   the end of build(), plus objects_.data()/size() so a copied or moved machine rebuilds).
2. World::step_spawners walks the cached spawner list (a shared snapshot, no vector per frame).
3. unit_opacity.cpp / gpu_skinning.cpp: UserObjectBindings keys are Ogre::String constants,
   not const char* that build a std::string (heap for the >15-char keys) at every lookup.
   GpuSkinning::step no longer rebuilds its refusal message every frame for an entity that
   was already noted at the same signature (note() logs once per mesh+message anyway).
4. The 5 s report gets one line with the cache's hits and rebuilds.
"""
from _modlib import ROOT, edit


def put(rel, old, new):
    """edit() for an insertion whose new text contains the old: skipped when already applied."""
    if new in (ROOT / rel).read_text(encoding="utf-8"):
        return
    edit(rel, old, new)


BUMP = "#if defined(TL_PLATFORM_ARKOS)\n    ++objects_version_;\n#endif\n"

# ---------------------------------------------------------------------------
# script.h
# ---------------------------------------------------------------------------
H = "src/core/script.h"

put(H,
    "    std::vector<std::pair<int64_t, UnitSpawner*>> unit_spawners();\n",
    "    std::vector<std::pair<int64_t, UnitSpawner*>> unit_spawners();\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    /// PORT (ArkOS speed, wpc): `unit_spawners()` as a shared snapshot kept between calls and\n"
    "    /// rebuilt only when the machine's objects change; holding the pointer keeps the list\n"
    "    /// alive while spawners run (as the vector returned by value did).\n"
    "    using SpawnerList = std::vector<std::pair<int64_t, UnitSpawner*>>;\n"
    "    std::shared_ptr<const SpawnerList> unit_spawner_list();\n"
    "    /// PORT (ArkOS speed, wpc): the shape cache's hits and rebuilds, for the 5 s report.\n"
    "    static void wpc_cache_stats(unsigned long long& hits, unsigned long long& rebuilds);\n"
    "#endif\n")

put(H,
    "    size_t unit_trigger_objects_ = 0;\n"
    "    void add_built(Object&& o, const tl::formats::CmpNode& node);\n",
    "    size_t unit_trigger_objects_ = 0;\n"
    "    void add_built(Object&& o, const tl::formats::CmpNode& node);\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    /// PORT (ArkOS speed, wpc): what the per-frame accessors ask of `objects_` (wires,\n"
    "    /// triggers, timelines, sound nodes, spawners), all fixed once an object is placed, so\n"
    "    /// counted again only when `objects_` changes: `objects_version_` is bumped wherever an\n"
    "    /// object is added or removed and when build() has linked the wires; `data`/`size` make a\n"
    "    /// copied or moved machine count again.\n"
    "    struct ShapeCache {\n"
    "        uint64_t version = ~uint64_t{0};\n"
    "        const Object* data = nullptr;\n"
    "        size_t size = 0;\n"
    "        size_t wires = 0;\n"
    "        size_t triggers = 0;\n"
    "        size_t timelines = 0;\n"
    "        bool sounds = false;\n"
    "        std::shared_ptr<const SpawnerList> spawners;\n"
    "    };\n"
    "    mutable ShapeCache shape_cache_;\n"
    "    uint64_t objects_version_ = 0;\n"
    "    /// The cache, brought up to date; null with TL_WPC_OFF=1 (the scans run as before).\n"
    "    const ShapeCache* shape() const;\n"
    "#endif\n")

# ---------------------------------------------------------------------------
# script.cpp
# ---------------------------------------------------------------------------
C = "src/core/script.cpp"

put(C,
    "#include <cstdio>\n#include <limits>\n#include <tuple>\n",
    "#include <cstdio>\n#include <cstdlib>\n#include <limits>\n#include <tuple>\n")

SHAPE_IMPL = (
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "namespace {\n"
    "// PORT (ArkOS speed, wpc): TL_WPC_OFF=1 runs the original scans (A/B).\n"
    "bool wpc_off() {\n"
    "    static const bool off = [] {\n"
    "        const char* v = std::getenv(\"TL_WPC_OFF\");\n"
    "        return v != nullptr && v[0] == '1';\n"
    "    }();\n"
    "    return off;\n"
    "}\n"
    "unsigned long long g_wpc_shape_hits = 0;\n"
    "unsigned long long g_wpc_shape_rebuilds = 0;\n"
    "}  // namespace\n"
    "\n"
    "void LevelScript::wpc_cache_stats(unsigned long long& hits, unsigned long long& rebuilds) {\n"
    "    hits = g_wpc_shape_hits;\n"
    "    rebuilds = g_wpc_shape_rebuilds;\n"
    "}\n"
    "\n"
    "// PORT (ArkOS speed, wpc): the counts the accessors below would walk objects_ for, counted\n"
    "// the same way, once per change of objects_.\n"
    "const LevelScript::ShapeCache* LevelScript::shape() const {\n"
    "    if (wpc_off()) return nullptr;\n"
    "    ShapeCache& s = shape_cache_;\n"
    "    if (s.spawners && s.version == objects_version_ && s.data == objects_.data() &&\n"
    "        s.size == objects_.size()) {\n"
    "        ++g_wpc_shape_hits;\n"
    "        return &s;\n"
    "    }\n"
    "    ++g_wpc_shape_rebuilds;\n"
    "    s.version = objects_version_;\n"
    "    s.data = objects_.data();\n"
    "    s.size = objects_.size();\n"
    "    s.wires = 0;\n"
    "    s.triggers = 0;\n"
    "    s.timelines = 0;\n"
    "    s.sounds = false;\n"
    "    static SpawnerList scratch;\n"
    "    scratch.clear();\n"
    "    for (const Object& o : objects_) {\n"
    "        for (const Membership& m : o.logic) s.wires += m.links.size();\n"
    "        if (o.type == type::kPlayerSphereTrigger || o.type == type::kPlayerBoxTrigger) ++s.triggers;\n"
    "        if (o.type == type::kUnitTrigger) ++s.triggers;\n"
    "        if (o.timeline != nullptr) ++s.timelines;\n"
    "        if (o.type == type::kSound) s.sounds = true;\n"
    "        if (o.type == type::kUnitSpawner && o.spawner) scratch.emplace_back(o.id, o.spawner.get());\n"
    "    }\n"
    "    // A unit spawned or removed changes no spawner: the old snapshot is kept.\n"
    "    if (!s.spawners || *s.spawners != scratch) {\n"
    "        s.spawners = std::make_shared<const SpawnerList>(scratch);\n"
    "    }\n"
    "    return &s;\n"
    "}\n"
    "\n"
    "// PORT (ArkOS speed, wpc): see the header.\n"
    "std::shared_ptr<const LevelScript::SpawnerList> LevelScript::unit_spawner_list() {\n"
    "    if (const ShapeCache* s = shape()) return s->spawners;\n"
    "    return std::make_shared<const SpawnerList>(unit_spawners());\n"
    "}\n"
    "#endif\n"
    "\n")

put(C,
    "bool LevelScript::has_wires() const {\n",
    SHAPE_IMPL +
    "bool LevelScript::has_wires() const {\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    if (const ShapeCache* s = shape()) return s->wires != 0;\n"
    "#endif\n")

put(C,
    "size_t LevelScript::wire_count() const {\n",
    "size_t LevelScript::wire_count() const {\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    if (const ShapeCache* s = shape()) return s->wires;\n"
    "#endif\n")

put(C,
    "size_t LevelScript::trigger_count() const {\n",
    "size_t LevelScript::trigger_count() const {\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    if (const ShapeCache* s = shape()) return s->triggers;\n"
    "#endif\n")

put(C,
    "bool LevelScript::timelines_playing() const {\n",
    "bool LevelScript::timelines_playing() const {\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    // No timeline among the objects: none can be playing.\n"
    "    if (const ShapeCache* s = shape(); s != nullptr && s->timelines == 0) return false;\n"
    "#endif\n")

put(C,
    "bool LevelScript::has_sound_nodes() const {\n",
    "bool LevelScript::has_sound_nodes() const {\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    if (const ShapeCache* s = shape()) return s->sounds;\n"
    "#endif\n")

# Every change of objects_ (and the wires' linking at the end of build()).
put(C,
    "    if (o.type == type::kUnitTrigger) ++unit_trigger_objects_;\n"
    "    objects_.push_back(std::move(o));\n",
    "    if (o.type == type::kUnitTrigger) ++unit_trigger_objects_;\n"
    "    objects_.push_back(std::move(o));\n" + BUMP)

put(C,
    "    objects_.clear();\n"
    "    unit_trigger_objects_ = 0;\n",
    "    objects_.clear();\n"
    "    unit_trigger_objects_ = 0;\n" + BUMP)

put(C,
    "    build_update_order();\n}\n",
    BUMP + "    build_update_order();\n}\n")

put(C,
    "    index_.emplace(id, objects_.size());\n"
    "    objects_.push_back(std::move(o));\n",
    "    index_.emplace(id, objects_.size());\n"
    "    objects_.push_back(std::move(o));\n" + BUMP)

put(C,
    "    objects_.erase(objects_.begin() + static_cast<std::ptrdiff_t>(it->second));\n",
    "    objects_.erase(objects_.begin() + static_cast<std::ptrdiff_t>(it->second));\n" + BUMP)

# ---------------------------------------------------------------------------
# world_spawners.cpp
# ---------------------------------------------------------------------------
put("src/core/world_spawners.cpp",
    "        for (const auto& entry : view.script->unit_spawners()) {\n",
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "        // PORT (ArkOS speed, wpc): the machine's kept spawner list, not one built per frame;\n"
    "        // the snapshot is held across the updates as the returned vector was.\n"
    "        const std::shared_ptr<const tl::core::LevelScript::SpawnerList> spawners =\n"
    "            view.script->unit_spawner_list();\n"
    "        for (const auto& entry : *spawners) {\n"
    "#else\n"
    "        for (const auto& entry : view.script->unit_spawners()) {\n"
    "#endif\n")

# ---------------------------------------------------------------------------
# renderer_world.cpp: one report line
# ---------------------------------------------------------------------------
put("src/render/renderer_world.cpp",
    "                    ms(m.frame_phases.draw));\n",
    "                    ms(m.frame_phases.draw));\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "                {\n"
    "                    // PORT (ArkOS speed, wpc): the level machines' shape cache, cumulative.\n"
    "                    unsigned long long hits = 0, rebuilds = 0;\n"
    "                    tl::core::LevelScript::wpc_cache_stats(hits, rebuilds);\n"
    "                    TL_LOG_INFO(\"  wpc: script shape cache %llu hits, %llu rebuilds\", hits,\n"
    "                                rebuilds);\n"
    "                }\n"
    "#endif\n")

# ---------------------------------------------------------------------------
# unit_opacity.cpp: String keys
# ---------------------------------------------------------------------------
UO = "src/render/unit_opacity.cpp"


def string_key(rel, decl_old, name, value):
    put(rel, decl_old,
        "#if defined(TL_PLATFORM_ARKOS)\n"
        "// PORT (ArkOS speed, wpc): a String made once, not one per lookup.\n"
        f"const Ogre::String {name} = \"{value}\";\n"
        "#else\n" + decl_old + "#endif\n")


string_key(UO, 'const char* const kFadeKey = "tl/opacity";\n', "kFadeKey", "tl/opacity")
string_key(UO, 'const char* const kOpacityKey = "tl/opacity_value";\n', "kOpacityKey",
           "tl/opacity_value")
string_key(UO, 'const char* const kOutlineHiddenKey = "tl/outline_hidden";\n',
           "kOutlineHiddenKey", "tl/outline_hidden")

# ---------------------------------------------------------------------------
# gpu_skinning.cpp: String keys, the refusal message not rebuilt every frame
# ---------------------------------------------------------------------------
GS = "src/render/gpu_skinning.cpp"
string_key(GS, 'const char* const kTriedKey = "tl/gpu_skinning";\n', "kTriedKey",
           "tl/gpu_skinning")
put(GS,
    'const char* const kHandedKey = "tl/gpu_skinning_handed";\n',
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "// PORT (ArkOS speed, wpc): Strings made once, not one per lookup.\n"
    'const Ogre::String kHandedKey = "tl/gpu_skinning_handed";\n'
    "/// PORT (ArkOS speed, wpc): the signature an entity's refusal was noted at, so it is not\n"
    "/// rebuilt every frame only for note() to find it logged already.\n"
    'const Ogre::String kNotedKey = "tl/gpu_skinning_noted";\n'
    "bool wpc_off() {\n"
    "    static const bool off = [] {\n"
    '        const char* v = std::getenv("TL_WPC_OFF");\n'
    "        return v != nullptr && v[0] == '1';\n"
    "    }();\n"
    "    return off;\n"
    "}\n"
    "#else\n"
    'const char* const kHandedKey = "tl/gpu_skinning_handed";\n'
    "#endif\n")

put(GS,
    "            const Ogre::Any& handed_at = tags.getUserAny(kHandedKey);\n",
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "            if (!wpc_off()) {\n"
    "                const Ogre::Any& noted = tags.getUserAny(kNotedKey);\n"
    "                if (noted.has_value() && Ogre::any_cast<std::uint64_t>(noted) == now) continue;\n"
    "            }\n"
    "#endif\n"
    "            const Ogre::Any& handed_at = tags.getUserAny(kHandedKey);\n")

put(GS,
    '                note(entity, "was handed over but OGRE still skins it on the CPU: " + why);\n',
    '                note(entity, "was handed over but OGRE still skins it on the CPU: " + why);\n'
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "                if (!wpc_off()) tags.setUserAny(kNotedKey, Ogre::Any(now));\n"
    "#endif\n")

put(GS,
    "    entity->getUserObjectBindings().eraseUserAny(kHandedKey);\n",
    "    entity->getUserObjectBindings().eraseUserAny(kHandedKey);\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    entity->getUserObjectBindings().eraseUserAny(kNotedKey);\n"
    "#endif\n")

put(GS, "#include <algorithm>\n#include <vector>\n",
    "#include <algorithm>\n#include <cstdlib>\n#include <vector>\n")
