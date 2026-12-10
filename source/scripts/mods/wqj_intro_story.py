"""wqj: the new-game intro story screen (the class's INTRO_CINEMATIC, render/cinematic_menu.cpp), 2026-12-09.

The user: "the text appears real late, and the continue text doesn't have a button for A".
  - The port rebuilt the PC's cinematic screen (the Xbox archive carries none of its frame art), whose Continue is
    a mouse button with a caption and no pad picture. A on the pad is what continues (or skips the crawl): now the
    console's own A button (widgets1's `a_button`, which the setup paints the RG353V's red A) stands left of
    "Continue".
  - The crawl (CCinematicMenu::updateTextDisplay) starts the text one window height plus 50 px below its resting
    place, so the first quarter of its 10 s showed no text at all on the 640 x 480 screen (~2.5 s of art alone).
    The user then asked for the text at once ("make the text scroll instantly"): it now stands in its resting
    place from the first frame, as if the crawl had run, and A continues at once (a finished crawl's A is the
    button).
TL_WQJ_OFF=1: both as before. ArkOS only."""
from _modlib import edit

C = "src/render/cinematic_menu.cpp"

edit(C,
     "#include <algorithm>\n",
     "#include <algorithm>\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "#include <cstdlib>\n"
     "#endif\n")

edit(C,
     "    window_height_px_ = box_h;\n",
     "    window_height_px_ = box_h;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // TL wqj: the text in its resting place from the first frame (the user asked for it at once).\n"
     "    if (std::getenv(\"TL_WQJ_OFF\") == nullptr && crawl_.elapsed == 0.0f && crawl_.duration > 0.0f) {\n"
     "        crawl_.elapsed = crawl_.duration;\n"
     "    }\n"
     "#endif\n")

edit(C,
     "    btn_container->addChild(button_label_);\n",
     "    btn_container->addChild(button_label_);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // TL wqj: the pad's A (what continues) left of the caption: widgets1's `a_button`.\n"
     "    if (std::getenv(\"TL_WQJ_OFF\") == nullptr) {\n"
     "        const float label_px = label_h_rel * down;\n"
     "        const float glyph = label_px * 1.35f;\n"
     "        const float text_w = label_px * 4.2f;  // (\"Continue\" in the menu font, about 4.2 heights wide)\n"
     "        const float gx = btn_center_x * across - text_w * 0.5f - glyph - 3.0f * scale;\n"
     "        const float gy = btn_center_y * down + (label_px - glyph) * 0.5f;\n"
     "        add_panel(button_overlay_, frame_set_, frame_material_, frame_texture_, \"a_button\", gx, gy,\n"
     "                  glyph, glyph);\n"
     "    }\n"
     "#endif\n")
