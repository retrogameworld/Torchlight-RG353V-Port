"""ArkOS: the console main menu on a 4:3 screen (640x480), laid out like the Xbox 360's 16:9 one.
- The frame's corner caps are pinned to the screen's edges; on a 16:9 screen they stand (16:9 width - 4:3 width) / 2
  further out, so on 4:3 they are placed where a 16:9 screen has them (partly past the edge) and the bottom box opens
  around the prompt bar instead of squeezing between its prompts.
- The copyright line is right-aligned to the end of the 1024-unit strip (where the 16:9 screen ends it), instead of
  starting at the authored offset and running past the right edge.
- The bar's Start prompt (the port's "Continue" in place of the console's Credits) is left off: the Continue button
  already carries the Start glyph, and the word twice on one screen reads as a mistake."""
from _modlib import edit

M = "src/render/menu.cpp"

edit(M,
     "    start->hidden = !continue_available_;\n",
     "    start->hidden = !continue_available_;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // DIVERGENCE (ArkOS): no bar prompt; the Continue button keeps the Start glyph beside it.\n"
     "    start->hidden = true;\n"
     "#endif\n")

edit(M,
     "        const float left =\n"
     "            piece.centred ? (across - w) * 0.5f : piece.position.x.resolve(across, scale_);\n",
     "        float left =\n"
     "            piece.centred ? (across - w) * 0.5f : piece.position.x.resolve(across, scale_);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        // DIVERGENCE (ArkOS, 4:3): a corner cap stands where a 16:9 screen of this height has it.\n"
     "        if (!piece.centred) {\n"
     "            const float wide = down * 16.0f / 9.0f;\n"
     "            if (across < wide) left += (left + w * 0.5f < across * 0.5f ? -0.5f : 0.5f) * (wide - across);\n"
     "        }\n"
     "#endif\n")

edit(M,
     "    copyright_->setAlignment(Ogre::TextAreaOverlayElement::Left);\n"
     "    copyright_->setCharHeight(height / down);\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // DIVERGENCE (ArkOS, 4:3): inside the prompt bar's box, right-aligned against its right cap and level\n"
     "    // with the prompts (where the console's Credits prompt stood); from the authored place it runs past a 4:3\n"
     "    // screen's edge.\n"
     "    {\n"
     "        const float strip_left = (across - kConsoleWidth * scale_) * 0.5f;\n"
     "        float text_top = top_left.y.offset * scale_;\n"
     "        if (!bar_items_.empty()) {\n"
     "            const BarItem& item = bar_items_.front();\n"
     "            const float strip_top = down - kConsoleBottomBar * scale_;\n"
     "            const float box_top = strip_top + (item.y + item.text_y) * scale_;\n"
     "            text_top = box_top + (item.text_h * scale_ - height) * 0.5f;\n"
     "        }\n"
     "        copyright_->setAlignment(Ogre::TextAreaOverlayElement::Right);\n"
     "        copyright_->setCharHeight(height / down);\n"
     "        copyright_->setPosition((strip_left + (kConsoleWidth - 128.0f) * scale_) / across,\n"
     "                                text_top / down);\n"
     "        copyright_->show();\n"
     "        return;\n"
     "    }\n"
     "#endif\n"
     "    copyright_->setAlignment(Ogre::TextAreaOverlayElement::Left);\n"
     "    copyright_->setCharHeight(height / down);\n")

# The button column 25 px (at 640 wide) further left on a 4:3 screen, room for the backdrop shifted below.
edit(M,
     "    console_column_origin(across, down, column_left, column_top);\n\n    for (Button& button : buttons_) {\n",
     "    console_column_origin(across, down, column_left, column_top);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // DIVERGENCE (ArkOS, 4:3): the column a little nearer the edge, beside the shifted backdrop.\n"
     "    if (across < down * 16.0f / 9.0f) column_left -= 25.0f * across / 640.0f;\n"
     "#endif\n"
     "\n    for (Button& button : buttons_) {\n")

# The title backdrop framed like the 16:9 screen's right part: a horizontal lens shift (no change of perspective)
# while the title's main menu runs, so the lamp post at the right edge of the 16:9 picture is in view.
S = "src/render/renderer_session.cpp"
edit(S,
     "    m.title_menu_running = true;\n",
     "    m.title_menu_running = true;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // DIVERGENCE (ArkOS, 4:3): see scripts/mods/arkos_menu43.py.\n"
     "    // A little wider than the game's 35 degrees and shifted right: the hero and the wolf nearer the middle,\n"
     "    // the lamp post and the chest at the 16:9 picture's right edge still in view. Put back with the menu.\n"
     "    if (m.camera != nullptr) {\n"
     "        tl_menu_saved_fovy() = m.camera->getFOVy();\n"
     "        m.camera->setFOVy(Ogre::Degree(39.5f));\n"
     "        m.camera->setFrustumOffset(0.05f, 0.0f);\n"
     "    }\n"
     "#endif\n")
edit(S,
     "    m.title_menu_running = false;\n",
     "    m.title_menu_running = false;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (m.camera != nullptr) {\n"
     "        m.camera->setFrustumOffset(0.0f, 0.0f);\n"
     "        if (tl_menu_saved_fovy() > Ogre::Radian(0.0f)) m.camera->setFOVy(tl_menu_saved_fovy());\n"
     "    }\n"
     "#endif\n")
# The game's FOV kept while the title menu widens it.
edit(S,
     "#include \"render/renderer_impl.h\"\n",
     "#include \"render/renderer_impl.h\"\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "namespace {\n"
     "// The game's vertical FOV while the title menu frames its backdrop wider (scripts/mods/arkos_menu43.py).\n"
     "Ogre::Radian& tl_menu_saved_fovy() {\n"
     "    static Ogre::Radian saved(0.0f);\n"
     "    return saved;\n"
     "}\n"
     "}  // namespace\n"
     "#endif\n")
