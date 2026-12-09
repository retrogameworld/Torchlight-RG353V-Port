"""ArkOS: the console's [UI] layouts (pause menu, options, help, inventory, dialogs...) on a 4:3 screen.
The layouts were authored for the Xbox 360's 16:9 screen and are scaled by the screen's height, so a window placed by
its left offset lands where it would on a 16:9 screen of this height (853 px wide at 480): centred panels sit right
of the middle and windows near the right edge fall off a 640 px screen. On a screen narrower than 16:9, a window that
hangs off the whole screen (no parent, or a parent spanning it), is placed from the left (no centre/right anchor) and
has an authored width (not a share of its parent) keeps its size, while its centre moves to the same place across the
screen as on 16:9; a fixed-width window wider than 60% of the screen is narrowed by the same ratio. Windows anchored
to the centre or the right, or sized as a share of the screen (HUD bars), already follow any width and are left alone."""
from _modlib import edit

L = "src/render/layout_screen.cpp"

edit(L,
     "        if (node.h_anchor == 1) left += (parent_wide - wide) * 0.5f;\n"
     "        else if (node.h_anchor == 2) left += parent_wide - wide;\n",
     "        if (node.h_anchor == 1) left += (parent_wide - wide) * 0.5f;\n"
     "        else if (node.h_anchor == 2) left += parent_wide - wide;\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        // DIVERGENCE (ArkOS, 4:3): see scripts/mods/arkos_layout43.py.\n"
     "        float fitted_wide = wide;\n"
     "        {\n"
     "            const float wide169 = down * 16.0f / 9.0f;\n"
     "            const bool screen_parent =\n"
     "                parent == nullptr || (parent->left <= 0.001f && parent->width >= 0.999f);\n"
     "            if (across < wide169 - 0.5f && screen_parent && node.h_anchor == 0 &&\n"
     "                node.scale_wide == 0.0f) {\n"
     "                const float ratio = across / wide169;\n"
     "                const float left169 = node.scale_x * wide169 + node.off_x * scale;\n"
     "                const float centre = (left169 + wide * 0.5f) * ratio;\n"
     "                if (wide > across * 0.6f) fitted_wide = wide * ratio;\n"
     "                left = centre - fitted_wide * 0.5f;\n"
     "            }\n"
     "        }\n"
     "#else\n"
     "        const float fitted_wide = wide;\n"
     "#endif\n")

edit(L,
     "        node.width = wide / across;\n",
     "        node.width = fitted_wide / across;\n")

# The Options screen's frame centred on the screen, as the Help screen's already is (renderer_options.cpp): the [UI]
# twin of the console layout leaves it at the left edge, so its column sat left of the centred title.
edit("src/render/renderer_options.cpp",
     "    if (settings_screen.ready()) {\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    if (settings_screen.ready()) {\n"
     "        settings_screen.set_anchor(\"Window\", 1, 0);\n"
     "        settings_screen.refresh();\n"
     "    }\n"
     "#endif\n"
     "    if (settings_screen.ready()) {\n")
