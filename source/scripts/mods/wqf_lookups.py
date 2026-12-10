"""wqf: the mid-play hitches the user felt entering a dungeon, in fights and picking up gold (profiled 2026-12-09 on the
RG353V, frame-pointer build, frames over 40 ms):
  - `archive_paths_under(dir, suffix)`: its answers were kept per (dir, suffix), but every new question walked all
    ~22,000 archive entries (a lower-cased copy of each path): 17-23 ms the first time a monster's animation folder,
    a loot item's texture folder or the missiles folder was asked about - in the frame a monster spawned, an item
    dropped or a spawner fired. Now the entries are indexed once, by their lower-cased extension and sorted by their
    lower-cased folder, and a question is a binary search there; the answer is the same list in the same order.
    TL_WQF_OFF=1: the old walk. TL_WQF_CHECK=1: both, and a log line for any difference.
  - `update_menu()`: every gold pickup and every kill (the experience award) rebuilt the whole inventory menu
    (rows, stats, tray: 11-14 ms) while it was closed. Now a closed menu is only marked stale; it is rebuilt when it
    is opened (every way of opening it calls update_menu() once it is shown) and, should it be shown any other way,
    in the next frame. TL_WQF_MENU_OFF=1: the old behaviour.
  - `wardrobe_texture_for(mesh, dir, slot, set word)`: a dropped armour piece's texture, found by splitting every
    texture name in its folder into words, each drop (~9 ms in a kill's frame); the answer depends only on the
    archive and the three words, so it is kept. TL_WQF_OFF=1 also turns this off.
  - the level warm-up (wqc) also builds the missile index (`missile_named`, ~30 ms on the first spawner missile of a
    session) and wqd's item-by-type list (~14 ms on the first kill) behind the loading screen. TL_WQF_WARM_OFF=1: not.
ArkOS only."""
from _modlib import edit

A = "src/render/renderer_archive.cpp"
S = "src/render/renderer_screens.cpp"
P = "src/render/renderer_player.cpp"
D = "src/render/renderer_diagnostics.cpp"
R = "src/render/renderer.cpp"

# ---- archive_paths_under: an index by extension, sorted by folder ------------------------------------------------
edit(A,
     "#include <dirent.h>\n",
     "#include <dirent.h>\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "#include <algorithm>\n"
     "#include <cstdlib>\n"
     "#include <cstring>\n"
     "#endif\n")

edit(A,
     "std::unordered_map<std::string, std::vector<std::string>> g_paths_under;\n",
     "std::unordered_map<std::string, std::vector<std::string>> g_paths_under;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "// TL wqf: every archive entry once, by its lower-cased extension (\".skeleton\", \".cmp\"...), each list\n"
     "// sorted by the lower-cased folder, for archive_paths_under's questions.\n"
     "struct TlPathEntry {\n"
     "    std::string lower_path;\n"
     "    const Ogre::FileInfo* info;\n"
     "};\n"
     "std::unordered_map<std::string, std::vector<TlPathEntry>> g_tl_by_ext;\n"
     "bool g_tl_by_ext_built = false;\n"
     "#endif\n")

edit(A,
     "    g_archive_indexed = false;\n"
     "    g_paths_under.clear();\n"
     "}\n",
     "    g_archive_indexed = false;\n"
     "    g_paths_under.clear();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    g_tl_by_ext.clear();\n"
     "    g_tl_by_ext_built = false;\n"
     "#endif\n"
     "}\n")

edit(A,
     "    std::vector<std::string>& out = g_paths_under[key];\n"
     "    for (const auto& entry : g_archive_index) {\n",
     "    std::vector<std::string>& out = g_paths_under[key];\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // TL wqf: the extension's list, from the first folder at or after `prefix` while it starts with it; the\n"
     "    // same matches as the walk below (a name ending in `suffix` has `suffix`'s last extension), sorted alike.\n"
     "    static const bool tl_wqf_on = std::getenv(\"TL_WQF_OFF\") == nullptr;\n"
     "    static const bool tl_wqf_check = std::getenv(\"TL_WQF_CHECK\") != nullptr;\n"
     "    const char* tl_dot = std::strrchr(suffix, '.');\n"
     "    if (tl_wqf_on && tl_dot != nullptr) {\n"
     "        if (!g_tl_by_ext_built) {\n"
     "            g_tl_by_ext_built = true;\n"
     "            for (const auto& entry : g_archive_index) {\n"
     "                for (const Ogre::FileInfo& info : entry.second) {\n"
     "                    const std::string base = lowered(info.basename);\n"
     "                    const size_t at = base.rfind('.');\n"
     "                    g_tl_by_ext[at == std::string::npos ? std::string() : base.substr(at)].push_back(\n"
     "                        TlPathEntry{lowered(info.path), &info});\n"
     "                }\n"
     "            }\n"
     "            for (auto& bucket : g_tl_by_ext) {\n"
     "                std::stable_sort(bucket.second.begin(), bucket.second.end(),\n"
     "                                 [](const TlPathEntry& a, const TlPathEntry& b) {\n"
     "                                     return a.lower_path < b.lower_path;\n"
     "                                 });\n"
     "            }\n"
     "        }\n"
     "        const auto bucket = g_tl_by_ext.find(std::string(tl_dot));\n"
     "        if (bucket != g_tl_by_ext.end()) {\n"
     "            const std::vector<TlPathEntry>& list = bucket->second;\n"
     "            auto it = std::lower_bound(list.begin(), list.end(), prefix,\n"
     "                                       [](const TlPathEntry& e, const std::string& p) {\n"
     "                                           return e.lower_path < p;\n"
     "                                       });\n"
     "            for (; it != list.end() && it->lower_path.compare(0, prefix.size(), prefix) == 0; ++it) {\n"
     "                if (ends_with_lower(it->info->basename, suffix)) {\n"
     "                    out.push_back(it->info->path + it->info->basename);\n"
     "                }\n"
     "            }\n"
     "        }\n"
     "        std::sort(out.begin(), out.end());\n"
     "        if (!tl_wqf_check) return out;\n"
     "        std::vector<std::string> walked;\n"
     "        for (const auto& entry : g_archive_index) {\n"
     "            for (const Ogre::FileInfo& info : entry.second) {\n"
     "                if (!ends_with_lower(info.basename, suffix)) continue;\n"
     "                const std::string path = lowered(info.path);\n"
     "                if (path.size() < prefix.size()) continue;\n"
     "                if (path.compare(0, prefix.size(), prefix) != 0) continue;\n"
     "                walked.push_back(info.path + info.basename);\n"
     "            }\n"
     "        }\n"
     "        std::sort(walked.begin(), walked.end());\n"
     "        if (walked != out) {\n"
     "            TL_LOG_WARN(\"wqf check: '%s' '%s': index %zu path(s), walk %zu\", dir.c_str(), suffix,\n"
     "                        out.size(), walked.size());\n"
     "        } else {\n"
     "            TL_LOG_INFO(\"wqf check: '%s' '%s': %zu path(s), same\", dir.c_str(), suffix, out.size());\n"
     "        }\n"
     "        return out;\n"
     "    }\n"
     "#endif\n"
     "    for (const auto& entry : g_archive_index) {\n")

# ---- update_menu: a closed menu only marked stale --------------------------------------------------------------------
edit(S,
     "#include \"render/renderer_impl.h\"\n",
     "#include \"render/renderer_impl.h\"\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "#include <cstdlib>\n"
     "#endif\n")

edit(S,
     "namespace tl::render {\n",
     "namespace tl::render {\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "// TL wqf: the inventory menu's rows wait while it is closed (update_menu); renderer_player.cpp catches up.\n"
     "bool g_tl_menu_stale = false;\n"
     "static bool tl_wqf_menu_on() {\n"
     "    static const bool on = std::getenv(\"TL_WQF_MENU_OFF\") == nullptr;\n"
     "    return on;\n"
     "}\n"
     "#endif\n")

edit(S,
     "    if (player_inventory.effect_context().types == nullptr) refresh_inventory_effects();\n"
     "\n",
     "    if (player_inventory.effect_context().types == nullptr) refresh_inventory_effects();\n"
     "\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // TL wqf: nothing of the menu is on screen: its rows, stats and tray wait for it to open (each way of\n"
     "    // opening it calls this once it shows). The character's hit points are kept as before.\n"
     "    if (tl_wqf_menu_on() && !inventory_menu.visible() && !inventory_menu.item_select_open() &&\n"
     "        !inventory_menu.pet_commands_open() && !inventory_menu.spell_remove_open()) {\n"
     "        player_character.set_hp(player_health.current, player_health.max);\n"
     "        g_tl_menu_stale = true;\n"
     "        return;\n"
     "    }\n"
     "    g_tl_menu_stale = false;\n"
     "#endif\n"
     "\n")

# the headless open (main.cpp) refreshes before it shows: once more after
edit(S,
     "void Renderer::open_inventory() {\n"
     "    Impl& m = *impl_;\n"
     "    if (m.inventory_menu.ready()) {\n"
     "        m.update_menu();\n"
     "        m.inventory_menu.show();\n",
     "void Renderer::open_inventory() {\n"
     "    Impl& m = *impl_;\n"
     "    if (m.inventory_menu.ready()) {\n"
     "        m.update_menu();\n"
     "        m.inventory_menu.show();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        if (g_tl_menu_stale) m.update_menu();\n"
     "#endif\n")

edit(P,
     "    inventory_button_held = in.inventory;\n"
     "\n"
     "    step_keyboard_extras(in);\n",
     "    inventory_button_held = in.inventory;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    {\n"
     "        // TL wqf: a menu shown while its rows waited (renderer_screens.cpp) is refreshed now.\n"
     "        extern bool g_tl_menu_stale;\n"
     "        if (g_tl_menu_stale && inventory_menu.visible()) update_menu();\n"
     "    }\n"
     "#endif\n"
     "\n"
     "    step_keyboard_extras(in);\n")

# ---- the level warm-up: the missile index and the item-by-type list -----------------------------------------------
edit(D,
     "            self->ensure_skill_index();\n",
     "            self->ensure_skill_index();\n"
     "            // TL wqf: the missile index (the first spawner missile of a session) and wqd's item-by-type\n"
     "            // list (the first kill's loot roll), made here behind the loading screen.\n"
     "            if (std::getenv(\"TL_WQF_WARM_OFF\") == nullptr) {\n"
     "                (void)self->missile_named(std::string());\n"
     "                SpawnTables tl_tables;\n"
     "                self->build_spawn_context(tl_tables, true);\n"
     "                if (tl_tables.context.get_units_by_type) (void)tl_tables.context.get_units_by_type(0u);\n"
     "            }\n")


# ---- wardrobe_texture_for: kept per (folder, slot, set word) --------------------------------------------------------
edit(R,
     "    if (set_word.empty() || dir.empty() || slot.empty()) return {};\n"
     "\n"
     "    // The slot as a whole trailing word, with the other number allowed:\n",
     "    if (set_word.empty() || dir.empty() || slot.empty()) return {};\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // TL wqf: the answer depends only on the archive and these three words: kept.\n"
     "    static const bool tl_wqf_wardrobe = std::getenv(\"TL_WQF_OFF\") == nullptr;\n"
     "    static std::unordered_map<std::string, std::string> tl_wardrobe_found;\n"
     "    const std::string tl_key = lowered(dir) + '|' + slot + '|' + set_word;\n"
     "    if (tl_wqf_wardrobe) {\n"
     "        const auto kept = tl_wardrobe_found.find(tl_key);\n"
     "        if (kept != tl_wardrobe_found.end()) return kept->second;\n"
     "        std::string found = tl_wardrobe_texture_scan(dir, slot, set_word);\n"
     "        tl_wardrobe_found.emplace(tl_key, found);\n"
     "        return found;\n"
     "    }\n"
     "    return tl_wardrobe_texture_scan(dir, slot, set_word);\n"
     "}\n"
     "\n"
     "// TL wqf: the original body of wardrobe_texture_for, called once per question.\n"
     "std::string tl_wardrobe_texture_scan(const std::string& dir, const std::string& slot,\n"
     "                                     const std::string& set_word) {\n"
     "#endif\n"
     "\n"
     "    // The slot as a whole trailing word, with the other number allowed:\n")
edit(R,
     "std::string wardrobe_texture_for(const std::string& mesh_name, const std::string& dir,\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "std::string tl_wardrobe_texture_scan(const std::string& dir, const std::string& slot,\n"
     "                                     const std::string& set_word);\n"
     "#endif\n"
     "std::string wardrobe_texture_for(const std::string& mesh_name, const std::string& dir,\n")
