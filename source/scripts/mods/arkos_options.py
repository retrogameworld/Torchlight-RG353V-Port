"""ArkOS: the Options screen's Storage row (hidden on consoles without a device picker) is "Show FPS",
as iOS makes it Text Size. A, left or right toggles the FPS counter and saves it to config.txt (fps=1/0),
which the launcher turns into --fps at the next start."""
from _modlib import edit

R = "src/render/renderer_options.cpp"

edit(R,
     '#include "core/settings_menu.h"\n',
     '#include "core/settings_menu.h"\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '#include "core/perf_tuning.h"\n'
     '#endif\n')

edit(R,
     '    settings_menu.text_size_row = true;\n'
     '#endif\n',
     '    settings_menu.text_size_row = true;\n'
     '#endif\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '    // DIVERGENCE (platform): on ArkOS the Storage row is Show FPS.\n'
     '    settings_menu.storage_hidden = false;\n'
     '#endif\n')

edit(R,
     '    settings_screen.set_checked("ShowBlood", settings_menu.show_blood);\n',
     '    settings_screen.set_checked("ShowBlood", settings_menu.show_blood);\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '    settings_screen.set_caption("Text24", stats_overlay_on ? "Show FPS: On" : "Show FPS: Off");\n'
     '#endif\n')

edit(R,
     '    const tl::core::SettingsPress press = settings_menu.press(code, settings);\n',
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '    if (settings_menu.focused() == tl::core::SettingsControl::Storage &&\n'
     '        (code == tl::core::kMenuPadA || code == tl::core::kMenuPadLeft ||\n'
     '         code == tl::core::kMenuPadRight)) {\n'
     '        set_stats_overlay(!stats_overlay_on);\n'
     '        tl::perf::set_value("fps", stats_overlay_on ? "1" : "0");\n'
     '        play_ui(tl::core::InterfaceSound::Navigate);\n'
     '        refresh_settings_menu();\n'
     '        return;\n'
     '    }\n'
     '#endif\n'
     '    const tl::core::SettingsPress press = settings_menu.press(code, settings);\n')
