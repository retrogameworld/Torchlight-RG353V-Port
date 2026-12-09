"""Helper wpa, round 2: World-side per-frame lookups on the RG353V.

Parts (A/B: TL_WPA_OFF unset = all on; "1"/"all" = everything off; "r2" = this round's parts off;
or a comma list of part tags; TL_WPA_CHECK=1 also runs the upstream lookup and reports mismatches):
  machines  World::machines() hands out a shared snapshot (MachineViews) that is reused while it still
            equals, element by element, what upstream would build: no vector, no malloc per call.
  nodes     World::nodes_of(): a machine -> nested_scripts index memo, checked on use with upstream's
            own condition, else upstream's search.
  books     UnitBook::find and AnimationManifest::tags_for: a front memo keyed by the exact spelling
            asked (no case folding, no stem string, no three map lookups).
  props     the ground-label and item-pick loops: per-unit-name memos of NONSELECTABLE and of the
            trigger prop (a reference to World::trigger_props' entry, no struct-of-strings copy), and
            the cheap rejecting test (on screen / within reach) first.
Guarded by TL_PLATFORM_ARKOS; upstream code kept in the #else. The switch is core/wpa_switch.h in
arkos-wip/wpa/.
"""
from _modlib import edit

A = "#if defined(TL_PLATFORM_ARKOS)\n"
E = "#endif\n"
INC = A + '#include "core/wpa_switch.h"\n' + E

# ---------------------------------------------------------------------------------------------------------------
# world_state.h: the snapshot handle and the memos' storage.
MV_END = (
    "        bool particle = false;  ///< `NestedScript::particle`: no logic state of its own is stored\n"
    "    };\n")
edit("src/core/world_state.h", MV_END, MV_END +
     A +
     "    /// Torchlight (RG353V, wpa r2): what machines() hands out, a snapshot shared with World's\n"
     "    /// memo while it still equals what upstream would build. Ranges as a vector does (its\n"
     "    /// iterators are not const: `for (MachineView& v : machines())`) and converts to one.\n"
     "    class MachineViews {\n"
     "    public:\n"
     "        using iterator = std::vector<MachineView>::iterator;\n"
     "        explicit MachineViews(std::shared_ptr<std::vector<MachineView>> list)\n"
     "            : list_(std::move(list)) {}\n"
     "        iterator begin() const { return list_->begin(); }\n"
     "        iterator end() const { return list_->end(); }\n"
     "        size_t size() const { return list_->size(); }\n"
     "        bool empty() const { return list_->empty(); }\n"
     "        MachineView& operator[](size_t i) const { return (*list_)[i]; }\n"
     "        operator std::vector<MachineView>() const { return *list_; }\n"
     "\n"
     "    private:\n"
     "        std::shared_ptr<std::vector<MachineView>> list_;\n"
     "    };\n"
     "    /// machines()'s last list (wpa r2 'machines').\n"
     "    std::shared_ptr<std::vector<MachineView>> machines_memo;\n"
     "    /// nodes_of(): a machine's index in `nested_scripts`, checked on use (wpa r2 'nodes').\n"
     "    std::unordered_map<const tl::core::LevelScript*, size_t> nodes_of_memo;\n"
     "    /// trigger_prop_of() and non_selectable_prop_of() by the exact spelling asked (wpa r2\n"
     "    /// 'props'). `trigger_props` and `non_selectable_units` are only ever added to.\n"
     "    std::unordered_map<std::string, const TriggerProp*> trigger_prop_memo;\n"
     "    std::unordered_map<std::string, bool> non_selectable_memo;\n" +
     E)

# ---------------------------------------------------------------------------------------------------------------
# world.h: the declarations.
edit("src/core/world.h",
     "    std::vector<MachineView> machines();\n",
     A + "    MachineViews machines();\n" + "#else\n" + "    std::vector<MachineView> machines();\n" + E)
edit("src/core/world.h",
     "    bool non_selectable_prop(const std::string& unit);\n",
     "    bool non_selectable_prop(const std::string& unit);\n" +
     A +
     "    /// Torchlight (RG353V, wpa r2 'props'): non_selectable_prop() and trigger_prop() kept by the\n"
     "    /// exact spelling asked; the prop by reference into `trigger_props` (never erased).\n"
     "    bool non_selectable_prop_of(const std::string& unit);\n"
     "    const TriggerProp& trigger_prop_of(const std::string& unit);\n" +
     E)

# ---------------------------------------------------------------------------------------------------------------
# world_session.cpp: machines().
edit("src/core/world_session.cpp", '#include "core/world.h"\n', '#include "core/world.h"\n' + INC)
MACHINES_UP = (
    "std::vector<World::MachineView> World::machines() {\n"
    "    std::vector<MachineView> out;\n"
    "    MachineView own;\n"
    "    own.script = &script;\n"
    "    own.nodes = &scripted_nodes;\n"
    "    out.push_back(own);\n"
    "    for (NestedScript& machine : nested_scripts) {\n"
    "        if (machine.retired) continue;\n"
    "        MachineView view;\n"
    "        view.script = &machine.script;\n"
    "        view.nodes = &machine.nodes;\n"
    "        view.scene = machine.scene;\n"
    "        view.hierarchy = machine.hierarchy;\n"
    "        view.owner = machine.owner;\n"
    "        view.particle = machine.particle;\n"
    "        out.push_back(view);\n"
    "    }\n"
    "    return out;\n"
    "}\n")
MACHINES_NEW = (
    "// Torchlight (RG353V, wpa r2 'machines'): upstream built this list (several reallocations) on\n"
    "// every call, 40-odd callers, some per unit. The last list is kept and handed out shared while\n"
    "// it equals, element by element, what upstream would build now (so no mutation site has to be\n"
    "// hunted, and a caller that edited its `MachineView&` is repaired). A changed list is rewritten\n"
    "// in place when nobody holds it, else made anew: a holder's walk keeps its snapshot.\n"
    "World::MachineViews World::machines() {\n"
    "    static const bool on = tl::core::wpa_r2_on(\"machines\");\n"
    "    static const bool check = tl::core::wpa_r2_check();\n"
    "    const auto fill = [this](std::vector<MachineView>& out) {\n"
    "        out.clear();\n"
    "        MachineView own;\n"
    "        own.script = &script;\n"
    "        own.nodes = &scripted_nodes;\n"
    "        out.push_back(own);\n"
    "        for (NestedScript& machine : nested_scripts) {\n"
    "            if (machine.retired) continue;\n"
    "            MachineView view;\n"
    "            view.script = &machine.script;\n"
    "            view.nodes = &machine.nodes;\n"
    "            view.scene = machine.scene;\n"
    "            view.hierarchy = machine.hierarchy;\n"
    "            view.owner = machine.owner;\n"
    "            view.particle = machine.particle;\n"
    "            out.push_back(view);\n"
    "        }\n"
    "    };\n"
    "    if (!on) {\n"
    "        auto list = std::make_shared<std::vector<MachineView>>();\n"
    "        fill(*list);\n"
    "        return MachineViews(std::move(list));\n"
    "    }\n"
    "    bool same = false;\n"
    "    if (machines_memo) {\n"
    "        const std::vector<MachineView>& had = *machines_memo;\n"
    "        same = !had.empty() && had[0].script == &script && had[0].nodes == &scripted_nodes &&\n"
    "               had[0].scene == 0 && had[0].hierarchy == 0 && had[0].owner == 0 &&\n"
    "               !had[0].particle;\n"
    "        size_t i = 1;\n"
    "        if (same) {\n"
    "            for (NestedScript& machine : nested_scripts) {\n"
    "                if (machine.retired) continue;\n"
    "                if (i == had.size()) {\n"
    "                    same = false;\n"
    "                    break;\n"
    "                }\n"
    "                const MachineView& view = had[i++];\n"
    "                if (view.script != &machine.script || view.nodes != &machine.nodes ||\n"
    "                    view.scene != machine.scene || view.hierarchy != machine.hierarchy ||\n"
    "                    view.owner != machine.owner || view.particle != machine.particle) {\n"
    "                    same = false;\n"
    "                    break;\n"
    "                }\n"
    "            }\n"
    "        }\n"
    "        if (same && i != had.size()) same = false;\n"
    "    }\n"
    "    if (!same) {\n"
    "        if (!machines_memo || machines_memo.use_count() != 1) {\n"
    "            auto list = std::make_shared<std::vector<MachineView>>();\n"
    "            list->reserve(nested_scripts.size() + 1);\n"
    "            machines_memo = std::move(list);\n"
    "        }\n"
    "        fill(*machines_memo);\n"
    "    }\n"
    "    if (check) {\n"
    "        static unsigned mismatches = 0;\n"
    "        std::vector<MachineView> upstream;\n"
    "        fill(upstream);\n"
    "        const std::vector<MachineView>& had = *machines_memo;\n"
    "        bool equal = upstream.size() == had.size();\n"
    "        for (size_t i = 0; equal && i < had.size(); ++i) {\n"
    "            const MachineView& a = upstream[i];\n"
    "            const MachineView& b = had[i];\n"
    "            equal = a.script == b.script && a.nodes == b.nodes && a.scene == b.scene &&\n"
    "                    a.hierarchy == b.hierarchy && a.owner == b.owner && a.particle == b.particle;\n"
    "        }\n"
    "        if (!equal && ++mismatches <= 8) {\n"
    "            TL_LOG_ERROR(\"wpa check: machines() kept %zu views, upstream %zu (mismatch %u)\",\n"
    "                         had.size(), upstream.size(), mismatches);\n"
    "        }\n"
    "    }\n"
    "    return MachineViews(machines_memo);\n"
    "}\n")
edit("src/core/world_session.cpp", MACHINES_UP, A + MACHINES_NEW + "#else\n" + MACHINES_UP + E)

# ---------------------------------------------------------------------------------------------------------------
# world_effects.cpp: nodes_of(), trigger_prop_of(), non_selectable_prop_of().
edit("src/core/world_effects.cpp", '#include "core/world.h"\n', '#include "core/world.h"\n' + INC)
NODES_UP = (
    "World::NodeMap* World::nodes_of(tl::core::LevelScript* machine) {\n"
    "    // machines()'s order, without building its list.\n"
    "    if (machine == &script) return &scripted_nodes;\n"
    "    for (NestedScript& nested : nested_scripts) {\n"
    "        if (!nested.retired && &nested.script == machine) return &nested.nodes;\n"
    "    }\n"
    "    return nullptr;\n"
    "}\n")
NODES_NEW = (
    "// Torchlight (RG353V, wpa r2 'nodes'): where each machine was last found in `nested_scripts`,\n"
    "// taken only when that entry still passes upstream's own test (exact: one entry per address),\n"
    "// else upstream's search, which records it.\n"
    "World::NodeMap* World::nodes_of(tl::core::LevelScript* machine) {\n"
    "    static const bool on = tl::core::wpa_r2_on(\"nodes\");\n"
    "    static const bool check = tl::core::wpa_r2_check();\n"
    "    // machines()'s order, without building its list.\n"
    "    if (machine == &script) return &scripted_nodes;\n"
    "    const auto search = [this, machine]() -> NodeMap* {\n"
    "        for (NestedScript& nested : nested_scripts) {\n"
    "            if (!nested.retired && &nested.script == machine) return &nested.nodes;\n"
    "        }\n"
    "        return nullptr;\n"
    "    };\n"
    "    if (!on) return search();\n"
    "    NodeMap* found = nullptr;\n"
    "    const auto memo = nodes_of_memo.find(machine);\n"
    "    if (memo != nodes_of_memo.end() && memo->second < nested_scripts.size()) {\n"
    "        NestedScript& nested = nested_scripts[memo->second];\n"
    "        if (!nested.retired && &nested.script == machine) found = &nested.nodes;\n"
    "    }\n"
    "    if (found == nullptr) {\n"
    "        size_t index = 0;\n"
    "        for (NestedScript& nested : nested_scripts) {\n"
    "            if (!nested.retired && &nested.script == machine) {\n"
    "                found = &nested.nodes;\n"
    "                if (nodes_of_memo.size() >= 1024) nodes_of_memo.clear();\n"
    "                nodes_of_memo[machine] = index;\n"
    "                break;\n"
    "            }\n"
    "            ++index;\n"
    "        }\n"
    "    }\n"
    "    if (check) {\n"
    "        static unsigned mismatches = 0;\n"
    "        if (search() != found && ++mismatches <= 8) {\n"
    "            TL_LOG_ERROR(\"wpa check: nodes_of() memo disagrees with the search (mismatch %u)\",\n"
    "                         mismatches);\n"
    "        }\n"
    "    }\n"
    "    return found;\n"
    "}\n"
    "\n"
    "// Torchlight (RG353V, wpa r2 'props'): the label and pick loops ask per trigger per frame;\n"
    "// upstream lowers the name (a string) and looks it up, and trigger_prop() copies a struct of\n"
    "// strings. Kept by the exact spelling: the first ask goes through upstream (its lazy load and\n"
    "// cache), later ones are one hash lookup. Both upstream caches are only ever added to.\n"
    "bool World::non_selectable_prop_of(const std::string& unit) {\n"
    "    static const bool on = tl::core::wpa_r2_on(\"props\");\n"
    "    if (!on) return non_selectable_prop(unit);\n"
    "    const auto memo = non_selectable_memo.find(unit);\n"
    "    if (memo != non_selectable_memo.end()) return memo->second;\n"
    "    const bool answer = non_selectable_prop(unit);\n"
    "    if (non_selectable_memo.size() >= 4096) non_selectable_memo.clear();\n"
    "    non_selectable_memo.emplace(unit, answer);\n"
    "    return answer;\n"
    "}\n"
    "\n"
    "const World::TriggerProp& World::trigger_prop_of(const std::string& unit) {\n"
    "    static const bool on = tl::core::wpa_r2_on(\"props\");\n"
    "    if (on) {\n"
    "        const auto memo = trigger_prop_memo.find(unit);\n"
    "        if (memo != trigger_prop_memo.end()) return *memo->second;\n"
    "    }\n"
    "    TriggerProp ignored;\n"
    "    trigger_prop(unit, ignored);\n"
    "    // trigger_prop() files every name it is asked, found or not, under lowered(unit).\n"
    "    const auto filed = trigger_props.find(lowered(unit));\n"
    "    if (filed == trigger_props.end()) {\n"
    "        static const TriggerProp kNone;\n"
    "        return kNone;  // not filed after all: answered empty, not memoised\n"
    "    }\n"
    "    const TriggerProp& kept = filed->second;\n"
    "    if (on) {\n"
    "        if (trigger_prop_memo.size() >= 4096) trigger_prop_memo.clear();\n"
    "        trigger_prop_memo.emplace(unit, &kept);\n"
    "    }\n"
    "    return kept;\n"
    "}\n")
edit("src/core/world_effects.cpp", NODES_UP, A + NODES_NEW + "#else\n" + NODES_UP + E)

# ---------------------------------------------------------------------------------------------------------------
# units.h / units.cpp: UnitBook::find's front memo.
edit("src/core/units.h", "#include <array>\n", "#include <array>\n" + A + "#include <unordered_map>\n" + E)
edit("src/core/units.h",
     "    void clear() { by_name_.clear(); }\n",
     A +
     "    void clear() {\n"
     "        by_name_.clear();\n"
     "        memo_.map.clear();\n"
     "    }\n"
     "#else\n"
     "    void clear() { by_name_.clear(); }\n" +
     E)
edit("src/core/units.h",
     "    std::map<std::string, UnitStats, NameLess> by_name_;\n",
     "    std::map<std::string, UnitStats, NameLess> by_name_;\n" +
     A +
     "    /// Torchlight (RG353V, wpa r2 'books'): find() by the exact spelling asked, a miss kept as\n"
     "    /// nullptr; emptied by every change of `by_name_` (whose nodes never move) and never\n"
     "    /// carried by a copy or a move (it points into this book's map).\n"
     "    struct FindMemo {\n"
     "        FindMemo() = default;\n"
     "        FindMemo(const FindMemo&) {}\n"
     "        FindMemo& operator=(const FindMemo&) {\n"
     "            map.clear();\n"
     "            return *this;\n"
     "        }\n"
     "        std::unordered_map<std::string, const UnitStats*> map;\n"
     "    };\n"
     "    mutable FindMemo memo_;\n" +
     E)
edit("src/core/units.cpp", "#include <cctype>\n",
     "#include <cctype>\n" + A + '#include "core/log.h"\n#include "core/wpa_switch.h"\n' + E)
ADD_UP = (
    "void UnitBook::add(const std::string& name, const UnitStats& stats) {\n"
    "    if (name.empty()) return;\n"
    "    by_name_[key_of(name)] = stats;\n"
    "}\n")
edit("src/core/units.cpp", ADD_UP,
     "void UnitBook::add(const std::string& name, const UnitStats& stats) {\n"
     "    if (name.empty()) return;\n"
     "    by_name_[key_of(name)] = stats;\n" +
     A + "    memo_.map.clear();\n" + E +
     "}\n")
FIND_UP = (
    "const UnitStats* UnitBook::find(const std::string& name) const {\n"
    "    const auto it = by_name_.find(name);\n"
    "    return it == by_name_.end() ? nullptr : &it->second;\n"
    "}\n")
FIND_NEW = (
    "const UnitStats* UnitBook::find(const std::string& name) const {\n"
    "    static const bool on = wpa_r2_on(\"books\");\n"
    "    static const bool check = wpa_r2_check();\n"
    "    const auto lookup = [this, &name]() -> const UnitStats* {\n"
    "        const auto it = by_name_.find(name);\n"
    "        return it == by_name_.end() ? nullptr : &it->second;\n"
    "    };\n"
    "    if (!on) return lookup();\n"
    "    const UnitStats* found = nullptr;\n"
    "    const auto memo = memo_.map.find(name);\n"
    "    if (memo != memo_.map.end()) {\n"
    "        found = memo->second;\n"
    "    } else {\n"
    "        found = lookup();\n"
    "        if (memo_.map.size() >= 4096) memo_.map.clear();\n"
    "        memo_.map.emplace(name, found);\n"
    "    }\n"
    "    if (check) {\n"
    "        static unsigned mismatches = 0;\n"
    "        if (lookup() != found && ++mismatches <= 8) {\n"
    "            TL_LOG_ERROR(\"wpa check: UnitBook::find('%s') memo disagrees (mismatch %u)\",\n"
    "                         name.c_str(), mismatches);\n"
    "        }\n"
    "    }\n"
    "    return found;\n"
    "}\n")
edit("src/core/units.cpp", FIND_UP, A + FIND_NEW + "#else\n" + FIND_UP + E)

# ---------------------------------------------------------------------------------------------------------------
# animation_manifest.h / .cpp: tags_for's front memo.
edit("src/core/animation_manifest.h", "#include <map>\n",
     "#include <map>\n" + A + "#include <unordered_map>\n" + E)
edit("src/core/animation_manifest.h",
     "    std::vector<std::string> order_;\n"
     "};\n",
     "    std::vector<std::string> order_;\n" +
     A +
     "    /// Torchlight (RG353V, wpa r2 'books'): tags_for() by the exact argument, the very list\n"
     "    /// upstream returns. Only from() fills the maps, on a fresh manifest; a copy or a move\n"
     "    /// starts empty (the pointers are into this manifest's maps).\n"
     "    struct TagsMemo {\n"
     "        TagsMemo() = default;\n"
     "        TagsMemo(const TagsMemo&) {}\n"
     "        TagsMemo& operator=(const TagsMemo&) {\n"
     "            map.clear();\n"
     "            return *this;\n"
     "        }\n"
     "        std::unordered_map<std::string, const std::vector<AnimationTag>*> map;\n"
     "    };\n"
     "    mutable TagsMemo memo_;\n" +
     E +
     "};\n")
edit("src/core/animation_manifest.cpp", "#include <cctype>\n",
     "#include <cctype>\n" + A + '#include "core/log.h"\n#include "core/wpa_switch.h"\n' + E)
TAGS_UP = (
    "const std::vector<AnimationTag>& AnimationManifest::tags_for(const std::string& animation) const {\n"
    "    const std::string stem = stem_of(animation);\n"
    "    const auto it = by_animation_.find(stem);\n"
    "    if (it != by_animation_.end()) return it->second;\n"
    "\n"
    "    // Asked for by state rather than by file: the engine names `Attack`, the mesh\n"
    "    // ships `Attack1`, and the manifest is keyed on the file.\n"
    "    const auto state = states_.find(state_of(stem));\n"
    "    if (state == states_.end()) return no_tags();\n"
    "    const auto found = by_animation_.find(state->second);\n"
    "    return found == by_animation_.end() ? no_tags() : found->second;\n"
    "}\n")
TAGS_NEW = (
    "const std::vector<AnimationTag>& AnimationManifest::tags_for(const std::string& animation) const {\n"
    "    static const bool on = wpa_r2_on(\"books\");\n"
    "    static const bool check = wpa_r2_check();\n"
    "    const auto lookup = [this, &animation]() -> const std::vector<AnimationTag>& {\n"
    "        const std::string stem = stem_of(animation);\n"
    "        const auto it = by_animation_.find(stem);\n"
    "        if (it != by_animation_.end()) return it->second;\n"
    "\n"
    "        // Asked for by state rather than by file: the engine names `Attack`, the mesh\n"
    "        // ships `Attack1`, and the manifest is keyed on the file.\n"
    "        const auto state = states_.find(state_of(stem));\n"
    "        if (state == states_.end()) return no_tags();\n"
    "        const auto found = by_animation_.find(state->second);\n"
    "        return found == by_animation_.end() ? no_tags() : found->second;\n"
    "    };\n"
    "    if (!on) return lookup();\n"
    "    const std::vector<AnimationTag>* tags = nullptr;\n"
    "    const auto memo = memo_.map.find(animation);\n"
    "    if (memo != memo_.map.end()) {\n"
    "        tags = memo->second;\n"
    "    } else {\n"
    "        tags = &lookup();\n"
    "        if (memo_.map.size() >= 1024) memo_.map.clear();\n"
    "        memo_.map.emplace(animation, tags);\n"
    "    }\n"
    "    if (check) {\n"
    "        static unsigned mismatches = 0;\n"
    "        if (&lookup() != tags && ++mismatches <= 8) {\n"
    "            TL_LOG_ERROR(\"wpa check: tags_for('%s') memo disagrees (mismatch %u)\",\n"
    "                         animation.c_str(), mismatches);\n"
    "        }\n"
    "    }\n"
    "    return *tags;\n"
    "}\n")
edit("src/core/animation_manifest.cpp", TAGS_UP, A + TAGS_NEW + "#else\n" + TAGS_UP + E)

# ---------------------------------------------------------------------------------------------------------------
# renderer_items.cpp: the ground-label and item-pick loops (the loops' own lines untouched).
edit("src/render/renderer_items.cpp", '#include "render/renderer_impl.h"\n',
     '#include "render/renderer_impl.h"\n' + INC)

LABELS_UP = (
    "            if (!view_of.armed) continue;\n"
    "            if (non_selectable_prop(view_of.unit)) continue;\n"
    "            // Passed over when hidden by its range or the camera (`+0x81`).\n"
    "            const auto shown = trigger_presence.find(instance_key(view_of.id, machine));\n"
    "            if (shown != trigger_presence.end() && !shown->second.presence.visible) continue;\n"
    "            TriggerProp prop;\n"
    "            trigger_prop(view_of.unit, prop);\n"
    "            if (prop.display_name.empty()) continue;  // no such unit to label\n"
    "            const Ogre::Vector3 at(view_of.at.x, view_of.at.y, view_of.at.z);\n"
    "            if (!on_screen(at)) continue;\n")
LABELS_NEW = (
    "            if (!view_of.armed) continue;\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "            // Torchlight (RG353V, wpa r2 'props'): the same tests, all pure filters, the cheap\n"
    "            // one (on screen) first; the prop by reference, NONSELECTABLE by name, memoised.\n"
    "            static const bool props_on = tl::core::wpa_r2_on(\"props\");\n"
    "            const Ogre::Vector3 at(view_of.at.x, view_of.at.y, view_of.at.z);\n"
    "            if (props_on && !on_screen(at)) continue;\n"
    "            if (non_selectable_prop_of(view_of.unit)) continue;\n"
    "            // Passed over when hidden by its range or the camera (`+0x81`).\n"
    "            const auto shown = trigger_presence.find(instance_key(view_of.id, machine));\n"
    "            if (shown != trigger_presence.end() && !shown->second.presence.visible) continue;\n"
    "            const TriggerProp& prop = trigger_prop_of(view_of.unit);\n"
    "            if (prop.display_name.empty()) continue;  // no such unit to label\n"
    "            if (!props_on && !on_screen(at)) continue;\n"
    "#else\n" +
    LABELS_UP[len("            if (!view_of.armed) continue;\n"):] +
    "#endif\n")
edit("src/render/renderer_items.cpp", LABELS_UP, LABELS_NEW)

CONSIDER_UP = (
    "                if (!view.armed) continue;\n"
    "                if (non_selectable_prop(view.unit)) continue;\n"
    "                const float dist = planar(Ogre::Vector3(view.at.x, view.at.y, view.at.z));\n"
    "                if (!(dist <= best)) continue;\n")
CONSIDER_NEW = (
    "                if (!view.armed) continue;\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "                // Torchlight (RG353V, wpa r2 'props'): the reach test (pure) before the name's.\n"
    "                const float dist = planar(Ogre::Vector3(view.at.x, view.at.y, view.at.z));\n"
    "                if (!(dist <= best)) continue;\n"
    "                if (non_selectable_prop_of(view.unit)) continue;\n"
    "#else\n" +
    CONSIDER_UP[len("                if (!view.armed) continue;\n"):] +
    "#endif\n")
edit("src/render/renderer_items.cpp", CONSIDER_UP, CONSIDER_NEW)

PROPS_UP = (
    "                    if (!view.armed) continue;\n"
    "                    if (non_selectable_prop(view.unit)) continue;\n")
edit("src/render/renderer_items.cpp", PROPS_UP,
     "                    if (!view.armed) continue;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "                    if (non_selectable_prop_of(view.unit)) continue;  // wpa r2 'props'\n"
     "#else\n"
     "                    if (non_selectable_prop(view.unit)) continue;\n"
     "#endif\n")
