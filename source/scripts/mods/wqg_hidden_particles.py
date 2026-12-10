"""wqg: no animation particles from a unit the level's script has hidden (2026-12-09).

The user: "when u start a new game and go left, there's a creature who does a spell and vanishes - that spell
keeps repeat drawing all the time". Town, new game: the level's animation controller
'FirstHenchmenPlayAttackAnimation' plays Alric's henchman's 'Rwand1' (1.27 s, looping) on load, and the intro
script hides him straight away (`script: hide 'FirstHenchmen'`, SetVisible off on his node). The animation kept
running hidden, and every loop its SPAWNPARTICLE key released media/particles/cinematics/shieldhit.layout at his
spot: 102 times in a 150 s walk, a shield-hit flash repeating where nobody stands.
Now a SPAWNPARTICLE / SPAWNPARTICLE_STOP_ON_DEATH key of a unit whose node, or a node above it, the script has
hidden (and whose entity that hide left invisible: an address a later level reuses doesn't count) places nothing;
shown again, it does as before. A unit's own HIDEMESH / FADEOUTMESH keys (a teleport's
vanish) are not script hides and keep their particles. TL_WQG_OFF=1: the old behaviour. ArkOS only."""
from _modlib import edit

W = "src/render/renderer_world.cpp"
P = "src/render/renderer_player.cpp"

edit(W,
     "#include <unordered_set>\n",
     "#include <unordered_set>\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "#include <cstdlib>\n"
     "#endif\n")

edit(W,
     "namespace tl::render {\n",
     "namespace tl::render {\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "// TL wqg: the nodes the level's script has hidden (SetVisible off), kept by renderer_player.cpp.\n"
     "static std::unordered_set<const void*> g_tl_script_hidden;\n"
     "void tl_wqg_script_visible(const void* node, bool on) {\n"
     "    if (on) {\n"
     "        g_tl_script_hidden.erase(node);\n"
     "    } else {\n"
     "        g_tl_script_hidden.insert(node);\n"
     "    }\n"
     "}\n"
     "// Whether `node` or a node above it is one of them.\n"
     "static bool tl_wqg_hidden(const Ogre::Node* node) {\n"
     "    static const bool on = std::getenv(\"TL_WQG_OFF\") == nullptr;\n"
     "    if (!on || g_tl_script_hidden.empty()) return false;\n"
     "    for (; node != nullptr; node = node->getParent()) {\n"
     "        if (g_tl_script_hidden.count(static_cast<const void*>(node)) != 0) return true;\n"
     "    }\n"
     "    return false;\n"
     "}\n"
     "#endif\n")

edit(W,
     "                now < was ? (was < when || now >= when) : (was < when && now >= when);\n"
     "            if (!passed) continue;\n",
     "                now < was ? (was < when || now >= when) : (was < when && now >= when);\n"
     "            if (!passed) continue;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "            // TL wqg: a unit the script has hidden releases no particles (a hidden looping cast).\n"
     "            if (spawns && unit.entity != nullptr && !unit.entity->getVisible() &&\n"
     "                tl_wqg_hidden(unit.entity->getParentSceneNode())) {\n"
     "                continue;\n"
     "            }\n"
     "#endif\n")

edit(P,
     "            case ScriptAction::SetVisible: {\n"
     "                for (auto it = range.first; it != range.second; ++it) {\n"
     "                    it->second->setVisible(event.on);\n"
     "                }\n",
     "            case ScriptAction::SetVisible: {\n"
     "                for (auto it = range.first; it != range.second; ++it) {\n"
     "                    it->second->setVisible(event.on);\n"
     "                }\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "                {\n"
     "                    // TL wqg: the nodes hidden by the script, for animation particles (renderer_world.cpp).\n"
     "                    void tl_wqg_script_visible(const void* node, bool on);\n"
     "                    for (auto it = range.first; it != range.second; ++it) {\n"
     "                        tl_wqg_script_visible(static_cast<const void*>(it->second), event.on);\n"
     "                    }\n"
     "                }\n"
     "#endif\n")
