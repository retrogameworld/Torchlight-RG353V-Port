"""wql: the character creation screen's scrolling sound (2026-12-09). The user: "when you enter the character
creation screen the scroll sound doesnt work". The main menu got the game's navigate sound (menunavigate.wav) when
its highlight moves (arkos_mods.py); the creation screen (`CharacterCreate`, run_character_create) never did.
Now a move of its focus - the console screen's column/row (`CNewGameMenu +0x20C/+0x210`), or on the PC screen the
class and the pet - plays it too. TL_WQL_OFF=1: silent as before. ArkOS only."""
from _modlib import edit

M = "src/render/menu.h"
S = "src/render/renderer_session.cpp"

edit(M,
     "    bool take_selection_changed();\n",
     "    bool take_selection_changed();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // TL wql: where the focus stands (column, row, class, pet), for the navigate sound.\n"
     "    int tl_focus_key() const {\n"
     "        return focus_.column * 1000 + focus_.row * 10 + selected_ * 100000 + (pet_ == \"Cat\" ? 1 : 0);\n"
     "    }\n"
     "#endif\n")

edit(S,
     "        action = m.create_screen.update(m.create_screen.with_pointer(input));\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        {\n"
     "            // TL wql: the focus moved: the navigate sound, as the main menu's.\n"
     "            const int tl_was = m.create_screen.tl_focus_key();\n"
     "            action = m.create_screen.update(m.create_screen.with_pointer(input));\n"
     "            static const bool tl_on = std::getenv(\"TL_WQL_OFF\") == nullptr;\n"
     "            if (tl_on && action == MenuAction::None && m.create_screen.tl_focus_key() != tl_was)\n"
     "                m.play_ui(tl::core::InterfaceSound::Navigate);\n"
     "        }\n"
     "#else\n"
     "        action = m.create_screen.update(m.create_screen.with_pointer(input));\n"
     "#endif\n")
