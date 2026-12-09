"""wpb round 4 (r4themes, r4labels): renderer per-unit steps, identical results.
Applied after the shared mods; every anchor matches once in that tree."""
from _modlib import edit

ITEMS = "src/render/renderer_items.cpp"
STATE = "src/core/world_state.h"
HUD_H = "src/render/game_hud.h"
HUD = "src/render/game_hud.cpp"

# ---- world_state.h: the memo fields ----------------------------------------------------------
edit(STATE,
     "        const std::vector<tl::core::AnimationTag>* wpc_tags = nullptr;\n#endif\n",
     "        const std::vector<tl::core::AnimationTag>* wpc_tags = nullptr;\n"
     "        /// PORT (ArkOS speed, wpb r4themes): `unit_types.id_of()` of `wpb_type_name`, the\n"
     "        /// unit type last asked; checked against the name on every use (the hierarchy is\n"
     "        /// loaded once and never changes after).\n"
     "        std::string wpb_type_name{};\n"
     "        uint32_t wpb_type = 0;\n"
     "        bool wpb_type_known = false;\n"
     "#endif\n")

edit(STATE,
     "        bool listed = true;\n"
     "        uint64_t made = 0;  ///< its turn in `items_made`\n"
     "    };\n\n"
     "    /// Level-local:",
     "        bool listed = true;\n"
     "        uint64_t made = 0;  ///< its turn in `items_made`\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        /// PORT (ArkOS speed, wpb r4labels): `unit_types.id_of(item.unittype)` for\n"
     "        /// `wpb_type_name`, checked against `item.unittype` on every use, so a copy or a\n"
     "        /// change of the item needs no invalidation.\n"
     "        std::string wpb_type_name{};\n"
     "        uint32_t wpb_type = 0;\n"
     "        bool wpb_type_known = false;\n"
     "#endif\n"
     "    };\n\n"
     "    /// Level-local:")

# ---- renderer_items.cpp ------------------------------------------------------------------------
edit(ITEMS,
     '#include "render/unit_opacity.h"\n',
     '#include "render/unit_opacity.h"\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '#include "core/wpb_r4_switch.h"\n'
     '\n'
     'namespace {\n'
     '// Torchlight (RG353V, wpb r4): `types.id_of(name)`, remembered with the name it answered.\n'
     '// `UnitTypeHierarchy` is filled once by load_unit_types() (`unit_types_loaded`), which both\n'
     '// callers run first, and never changes after: an equal name has the same id.\n'
     'uint32_t wpb_type_of(const tl::core::UnitTypeHierarchy& types, const std::string& name,\n'
     '                     std::string& memo_name, uint32_t& memo_type, bool& known) {\n'
     '    if (!known || memo_name != name) {\n'
     '        memo_type = types.id_of(name);\n'
     '        memo_name = name;\n'
     '        known = true;\n'
     '    } else if (tl::core::wpb_r4_check()) {\n'
     '        static unsigned reported = 0;\n'
     '        const uint32_t fresh = types.id_of(name);\n'
     '        if (fresh != memo_type && tl::core::wpb_r4_report(reported)) {\n'
     '            TL_LOG_ERROR("wpb check: type of \'%s\' memo %u, fresh %u", name.c_str(),\n'
     '                         static_cast<unsigned>(memo_type), static_cast<unsigned>(fresh));\n'
     '        }\n'
     '    }\n'
     '    return memo_type;\n'
     '}\n'
     '}  // namespace\n'
     '#endif\n')

edit(ITEMS,
     "        const uint32_t type = unit_types.id_of(stats != nullptr ? stats->unittype : std::string());\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        // Torchlight (RG353V, wpb r4themes): the type id remembered on the unit.\n"
     "        static const bool wpb_themes = tl::core::wpb_r4_themes();\n"
     "        static const std::string wpb_no_type;\n"
     "        const uint32_t type =\n"
     "            wpb_themes ? wpb_type_of(unit_types, stats != nullptr ? stats->unittype : wpb_no_type,\n"
     "                                     su.wpb_type_name, su.wpb_type, su.wpb_type_known)\n"
     "                       : unit_types.id_of(stats != nullptr ? stats->unittype : std::string());\n"
     "#else\n"
     "        const uint32_t type = unit_types.id_of(stats != nullptr ? stats->unittype : std::string());\n"
     "#endif\n")

# step_ground_labels: a dropped item whose label add() would refuse (item_label_wanted false:
# not highlighted and not within sqrt(20) of the hero, or breakable) is passed over before its
# facts and name are worked out. Everything skipped is pure (const queries, no draws).
edit(ITEMS,
     "        const tl::core::ItemStats& item = dropped.item;\n"
     "        const uint32_t type = unit_types.id_of(item.unittype);\n"
     "        tl::core::ItemLabelFacts facts;\n",
     "        const tl::core::ItemStats& item = dropped.item;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        // Torchlight (RG353V, wpb r4labels): the type id remembered on the item, and add()'s\n"
     "        // own refusal (the same query, the same floats) tested before the label facts.\n"
     "        static const bool wpb_labels = tl::core::wpb_r4_labels();\n"
     "        const uint32_t type =\n"
     "            wpb_labels ? wpb_type_of(unit_types, item.unittype,\n"
     "                                     dropped_items[i].wpb_type_name, dropped_items[i].wpb_type,\n"
     "                                     dropped_items[i].wpb_type_known)\n"
     "                       : unit_types.id_of(item.unittype);\n"
     "        if (wpb_labels && !tl::core::wpb_r4_check()) {\n"
     "            tl::core::ItemLabelQuery query;\n"
     "            query.highlighted = static_cast<int>(i) == item_targeted;\n"
     "            query.container = unit_types.isa(type, tl::core::unit_type::kContainer);\n"
     "            query.breakable = unit_types.isa(type, tl::core::unit_type::kBreakable);\n"
     "            query.distance_squared = (at - me).squaredLength();\n"
     "            query.show_items_held = false;\n"
     "            query.toggle_dropped_items = 0;\n"
     "            if (!tl::core::item_label_wanted(query)) continue;\n"
     "        }\n"
     "#else\n"
     "        const uint32_t type = unit_types.id_of(item.unittype);\n"
     "#endif\n"
     "        tl::core::ItemLabelFacts facts;\n")

# ---- game_hud.h / .cpp: no re-layout of an unchanged label list --------------------------------
edit(HUD_H,
     "    std::vector<GroundLabel> ground_labels_;\n",
     "    std::vector<GroundLabel> ground_labels_;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    /// Torchlight (RG353V, wpb r4labels): what the last full layout_labels() read besides\n"
     "    /// `ground_labels_`; set_ground_labels() of an equal list with an equal stamp returns\n"
     "    /// (the layout would set every element to what it already holds).\n"
     "    struct WpbLabelStamp {\n"
     "        unsigned width = 0, height = 0;\n"
     "        float line = 0.0f;\n"
     "        const void* font = nullptr;\n"
     "        const void* corner = nullptr;\n"
     "        float cw = 0.0f, ch = 0.0f;\n"
     "        bool stacked = false;\n"
     "        const void* slots = nullptr;\n"
     "        size_t count = 0;\n"
     "        bool operator==(const WpbLabelStamp& o) const;\n"
     "    };\n"
     "    WpbLabelStamp wpb_label_stamp() const;\n"
     "    WpbLabelStamp wpb_laid_stamp_{};\n"
     "    bool wpb_labels_laid_ = false;\n"
     "#endif\n")

edit(HUD,
     "#include <vector>\n",
     "#include <vector>\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "#include \"core/wpb_r4_switch.h\"\n"
     "\n"
     "#include <cstring>\n"
     "#endif\n")

edit(HUD,
     "    labels_.resize(kMaxGroundLabels);\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    wpb_labels_laid_ = false;\n"
     "#endif\n"
     "    labels_.resize(kMaxGroundLabels);\n")

edit(HUD,
     "    labels_.clear();\n"
     "    ground_labels_.clear();\n",
     "    labels_.clear();\n"
     "    ground_labels_.clear();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    wpb_labels_laid_ = false;\n"
     "#endif\n")

edit(HUD,
     "void GameHud::set_ground_labels(const std::vector<GroundLabel>& labels) {\n"
     "    ground_labels_ = labels;\n"
     "    layout_labels();\n"
     "}\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "namespace {\n"
     "bool wpb_same_float(float a, float b) { return std::memcmp(&a, &b, sizeof a) == 0; }\n"
     "\n"
     "bool wpb_same_label(const GroundLabel& a, const GroundLabel& b) {\n"
     "    return a.text == b.text && wpb_same_float(a.at_x, b.at_x) &&\n"
     "           wpb_same_float(a.at_y, b.at_y) && wpb_same_float(a.colour.r, b.colour.r) &&\n"
     "           wpb_same_float(a.colour.g, b.colour.g) && wpb_same_float(a.colour.b, b.colour.b) &&\n"
     "           wpb_same_float(a.colour.a, b.colour.a) && a.enabled == b.enabled &&\n"
     "           a.order == b.order;\n"
     "}\n"
     "\n"
     "// One overlay element as the layout leaves it.\n"
     "struct WpbElement {\n"
     "    float left, top, width, height;\n"
     "    bool visible;\n"
     "    std::string caption;\n"
     "    Ogre::ColourValue colour;\n"
     "    float char_height;\n"
     "};\n"
     "\n"
     "WpbElement wpb_element(const Ogre::OverlayElement* e) {\n"
     "    WpbElement out{e->getLeft(), e->getTop(), e->getWidth(), e->getHeight(), e->isVisible(),\n"
     "                   std::string(), Ogre::ColourValue::White, 0.0f};\n"
     "    if (const auto* text = dynamic_cast<const Ogre::TextAreaOverlayElement*>(e)) {\n"
     "        out.caption = text->getCaption();\n"
     "        out.colour = text->getColourTop();\n"
     "        out.char_height = text->getCharHeight();\n"
     "    }\n"
     "    return out;\n"
     "}\n"
     "\n"
     "bool wpb_same_element(const WpbElement& a, const WpbElement& b) {\n"
     "    return wpb_same_float(a.left, b.left) && wpb_same_float(a.top, b.top) &&\n"
     "           wpb_same_float(a.width, b.width) && wpb_same_float(a.height, b.height) &&\n"
     "           a.visible == b.visible && a.caption == b.caption && a.colour == b.colour &&\n"
     "           wpb_same_float(a.char_height, b.char_height);\n"
     "}\n"
     "}  // namespace\n"
     "\n"
     "bool GameHud::WpbLabelStamp::operator==(const WpbLabelStamp& o) const {\n"
     "    return width == o.width && height == o.height && wpb_same_float(line, o.line) &&\n"
     "           font == o.font && corner == o.corner && wpb_same_float(cw, o.cw) &&\n"
     "           wpb_same_float(ch, o.ch) && stacked == o.stacked && slots == o.slots &&\n"
     "           count == o.count;\n"
     "}\n"
     "\n"
     "// Everything layout_labels() reads besides `ground_labels_`, as it reads it.\n"
     "GameHud::WpbLabelStamp GameHud::wpb_label_stamp() const {\n"
     "    WpbLabelStamp s;\n"
     "    s.width = width_;\n"
     "    s.height = height_;\n"
     "    s.line = kFontSize * points_to_char_pixels() * (kConsoleLines / kNativeHeight);\n"
     "    s.font = labels_.empty() ? nullptr : labels_.front().text->getFont().get();\n"
     "    const Sprite* corner = sprite(kLabelFrame[0]);\n"
     "    s.corner = corner;\n"
     "    s.cw = corner != nullptr ? static_cast<float>(corner->rect->width) : 0.0f;\n"
     "    s.ch = corner != nullptr ? static_cast<float>(corner->rect->height) : 0.0f;\n"
     "    s.stacked = tl::core::stacked_labels_mod_on();\n"
     "    s.slots = labels_.empty() ? nullptr : static_cast<const void*>(labels_.data());\n"
     "    s.count = labels_.size();\n"
     "    return s;\n"
     "}\n"
     "#endif\n"
     "\n"
     "void GameHud::set_ground_labels(const std::vector<GroundLabel>& labels) {\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // Torchlight (RG353V, wpb r4labels): the same list over the same layout inputs needs\n"
     "    // no new layout: every setter would find its element already holding the value\n"
     "    // (overlay_set.h) and show() of a shown element is nothing.\n"
     "    static const bool wpb_on = tl::core::wpb_r4_labels();\n"
     "    if (wpb_on && wpb_labels_laid_ && labels.size() == ground_labels_.size() &&\n"
     "        wpb_label_stamp() == wpb_laid_stamp_) {\n"
     "        bool same = true;\n"
     "        for (size_t i = 0; same && i < labels.size(); ++i) {\n"
     "            same = wpb_same_label(labels[i], ground_labels_[i]);\n"
     "        }\n"
     "        if (same) {\n"
     "            if (!tl::core::wpb_r4_check()) return;\n"
     "            // The check: lay out anyway and compare every element with what it held.\n"
     "            std::vector<const Ogre::OverlayElement*> all;\n"
     "            for (const LabelSlot& slot : labels_) {\n"
     "                for (const Ogre::PanelOverlayElement* piece : slot.frame) all.push_back(piece);\n"
     "                all.push_back(slot.button);\n"
     "                all.push_back(slot.text);\n"
     "            }\n"
     "            std::vector<WpbElement> before;\n"
     "            before.reserve(all.size());\n"
     "            for (const Ogre::OverlayElement* e : all) before.push_back(wpb_element(e));\n"
     "            ground_labels_ = labels;\n"
     "            layout_labels();\n"
     "            static unsigned reported = 0;\n"
     "            for (size_t i = 0; i < all.size(); ++i) {\n"
     "                if (!wpb_same_element(before[i], wpb_element(all[i])) &&\n"
     "                    tl::core::wpb_r4_report(reported)) {\n"
     "                    TL_LOG_ERROR(\"wpb check: ground label element %zu changed by a re-layout\", i);\n"
     "                }\n"
     "            }\n"
     "            return;\n"
     "        }\n"
     "    }\n"
     "#endif\n"
     "    ground_labels_ = labels;\n"
     "    layout_labels();\n"
     "}\n")

edit(HUD,
     "        set_position(slot.text, (at.x + at.width * 0.5f) * pixel / across,\n"
     "                     (at.y + (at.height - line) * 0.5f) * pixel / down);\n"
     "        slot.text->show();\n"
     "    }\n"
     "}\n",
     "        set_position(slot.text, (at.x + at.width * 0.5f) * pixel / across,\n"
     "                     (at.y + (at.height - line) * 0.5f) * pixel / down);\n"
     "        slot.text->show();\n"
     "    }\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    wpb_laid_stamp_ = wpb_label_stamp();\n"
     "    wpb_labels_laid_ = true;\n"
     "#endif\n"
     "}\n")
