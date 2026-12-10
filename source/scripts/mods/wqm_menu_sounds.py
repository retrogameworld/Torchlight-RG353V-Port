"""wqm: the menus' open, close and scroll sounds everywhere (2026-12-09). The user: "when entering options there's a
sound of entering it, and exiting it - it should work for all menus ... and the load character screen - no
scrolling sound ... pls enable this to every menu item".
Options and the pause menu play InventoryOpen / InventoryClose (InterfaceSound::MenuOpen / MenuClose) and the
navigate click (menunavigate.wav) already, as do the inventory, its tabs, vendors and stashes, the stats page and
the waypoint menu's rows. The rest now do too:
  - Load Character: open when the screen comes up (once, not again when X shows another character), close on Back;
    the click on every selection move; open / close for its Delete Character box.
  - Help & Controls (World::toggle_help): open / close; the click on each scroll step of the stick.
  - New Character (run_character_create): open when it comes up, close on Back (its click is wql's).
  - The waypoint menu: open / close (its rows click already).
  - The NPC quest dialog: open / close (a close only when it was up), the click on its reward toggle.
TL_WQM_OFF=1: as before. ArkOS only."""
from _modlib import edit

W = "src/core/world.h"
O = "src/core/world_options.cpp"
S = "src/render/renderer_session.cpp"
P = "src/render/renderer_portal.cpp"
Q = "src/render/renderer_screens.cpp"
L = "src/render/renderer_player.cpp"

OPEN = "tl::core::InterfaceSound::MenuOpen"
CLOSE = "tl::core::InterfaceSound::MenuClose"
NAV = "tl::core::InterfaceSound::Navigate"

# ---- the switch ---------------------------------------------------------------------------------------------------
edit(W,
     "    void toggle_help();\n",
     "    void toggle_help();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // TL wqm: the menus' open / close / scroll sounds (TL_WQM_OFF=1: off).\n"
     "    static bool tl_wqm_on();\n"
     "#endif\n")

edit(O,
     "#include <cstring>\n",
     "#include <cstring>\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "#include <cstdlib>\n"
     "#endif\n")

# ---- Help & Controls ----------------------------------------------------------------------------------------------
edit(O,
     "    set_help_open(!howto_menu.open);\n"
     "}\n",
     "    set_help_open(!howto_menu.open);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (tl_wqm_on()) play_ui(howto_menu.open ? " + OPEN + " : " + CLOSE + ");\n"
     "#endif\n"
     "}\n"
     "\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "bool World::tl_wqm_on() {\n"
     "    static const bool on = std::getenv(\"TL_WQM_OFF\") == nullptr;\n"
     "    return on;\n"
     "}\n"
     "#endif\n")

edit(O,
     "    if (code == 0) return;\n"
     "    if (howto_menu.press(code).toggle) toggle_help();\n",
     "    if (code == 0) return;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (tl_wqm_on() && (code == tl::core::kMenuPadStickUp || code == tl::core::kMenuPadStickDown))\n"
     "        play_ui(" + NAV + ");\n"
     "#endif\n"
     "    if (howto_menu.press(code).toggle) toggle_help();\n")

# ---- Load Character -----------------------------------------------------------------------------------------------
edit(S,
     "    // The game's mods, which `selectCharacter` holds a save's against (none on the console).\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // TL wqm: the screen's open sound, once: X (view another character) comes back here.\n"
     "    static bool tl_load_open = false;\n"
     "    if (!tl_load_open) {\n"
     "        tl_load_open = true;\n"
     "        if (m.tl_wqm_on()) m.play_ui(" + OPEN + ");\n"
     "    }\n"
     "#endif\n"
     "    // The game's mods, which `selectCharacter` holds a save's against (none on the console).\n")

edit(S,
     "        tl::core::ContinuePress did = state.press(button, bumpers, /*loading=*/false, mods);\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        const int tl_sel = state.selected();\n"
     "        const bool tl_del = state.delete_confirm_shown();\n"
     "#endif\n"
     "        tl::core::ContinuePress did = state.press(button, bumpers, /*loading=*/false, mods);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        // TL wqm: the click on a move; the Delete Character box's open and close.\n"
     "        if (m.tl_wqm_on()) {\n"
     "            if (state.selected() != tl_sel) m.play_ui(" + NAV + ");\n"
     "            if (!tl_del && state.delete_confirm_shown()) m.play_ui(" + OPEN + ");\n"
     "            if (tl_del && !state.delete_confirm_shown() && !did.delete_file) m.play_ui(" + CLOSE + ");\n"
     "        }\n"
     "#endif\n")

edit(S,
     "    TL_LOG_INFO(\"load character: %s\", action == MenuAction::Continue        ? \"continue\"\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // TL wqm: leaving (not viewing another character): the next entry opens with its sound again; Back closes.\n"
     "    if (action != MenuAction::LoadCharacter) {\n"
     "        tl_load_open = false;\n"
     "        if (action == MenuAction::Back && m.tl_wqm_on()) m.play_ui(" + CLOSE + ");\n"
     "    }\n"
     "#endif\n"
     "    TL_LOG_INFO(\"load character: %s\", action == MenuAction::Continue        ? \"continue\"\n")

# ---- New Character --------------------------------------------------------------------------------------------------
edit(S,
     "    if (!chosen.empty()) show_player_class(chosen);\n"
     "\n"
     "    // Before anything has been pointed at, so it means the same on both targets.\n",
     "    if (!chosen.empty()) show_player_class(chosen);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (m.tl_wqm_on()) m.play_ui(" + OPEN + ");  // TL wqm: the screen's open sound\n"
     "#endif\n"
     "\n"
     "    // Before anything has been pointed at, so it means the same on both targets.\n")

edit(S,
     "    TL_LOG_INFO(\"character creation: %s (%s '%s', %s '%s')\",\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (action == MenuAction::Quit && m.tl_wqm_on()) m.play_ui(" + CLOSE + ");  // TL wqm: Back\n"
     "#endif\n"
     "    TL_LOG_INFO(\"character creation: %s (%s '%s', %s '%s')\",\n")

# ---- the waypoint menu ------------------------------------------------------------------------------------------------
edit(P,
     "    refresh_waypoint_menu();\n"
     "    waypoint_screen.show();\n",
     "    refresh_waypoint_menu();\n"
     "    waypoint_screen.show();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (tl_wqm_on()) play_ui(" + OPEN + ");  // TL wqm\n"
     "#endif\n")

edit(P,
     "    // `CWaypointMenu::setOpen(false)`.\n"
     "    waypoint_screen.hide();\n",
     "    // `CWaypointMenu::setOpen(false)`.\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (waypoint_screen.visible() && tl_wqm_on()) play_ui(" + CLOSE + ");  // TL wqm\n"
     "#endif\n"
     "    waypoint_screen.hide();\n")

# ---- the NPC quest dialog -------------------------------------------------------------------------------------------
edit(Q,
     "    quest_dialog.set_state(state);\n"
     "    quest_dialog.show();\n",
     "    quest_dialog.set_state(state);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (!quest_dialog.visible() && tl_wqm_on()) play_ui(" + OPEN + ");  // TL wqm\n"
     "#endif\n"
     "    quest_dialog.show();\n", count=2)

edit(Q,
     "    if (quest_dialog.visible()) stop_dialog_sound();\n"
     "    quest_dialog.hide();\n",
     "    if (quest_dialog.visible()) stop_dialog_sound();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (quest_dialog.visible() && tl_wqm_on()) play_ui(" + CLOSE + ");  // TL wqm\n"
     "#endif\n"
     "    quest_dialog.hide();\n")

edit(L,
     "            if (!inventory_stick_x_held) quest_dialog.toggle_rewards();\n",
     "            if (!inventory_stick_x_held) {\n"
     "                quest_dialog.toggle_rewards();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "                if (tl_wqm_on()) play_ui(" + NAV + ");  // TL wqm\n"
     "#endif\n"
     "            }\n")
