"""WP-D (PERF.md stage 2.1): the 3D scene at render_scale of the window, the interface sharp at 640x480.
The composer itself is the overlay's src/render/frame_composer.{h,cpp}; these are its hooks upstream.
ArkOS only, and at render_scale 1 (the default) the window's viewport is made exactly as before."""
from _modlib import edit

# Renderer::init: the world camera's viewport, from the composer.
edit("src/render/renderer.cpp",
     '#include "render/skinned_entities.h"\n',
     '#include "render/skinned_entities.h"\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '#include "core/perf_tuning.h"\n'
     '#include "render/frame_composer.h"\n'
     '#endif\n')

edit("src/render/renderer.cpp",
     '    Ogre::Viewport* viewport = m.window->addViewport(m.camera);\n'
     '    viewport->setVisibilityMask(kVisibilityWorld);\n'
     '    m.apply_scheme(viewport);\n',
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '    // The 3D scene into a texture at `render_scale` of the window, the interface over it at the\n'
     '    // window\'s size (render/frame_composer.h); at 1, the default, the window\'s own viewport as\n'
     '    // below. Never for a headless run: its dumps draw into targets of their own.\n'
     '    Ogre::Viewport* viewport = frame_composer::create(\n'
     '        m.root.get(), m.window, m.camera, config.headless ? 1.0f : tl::perf::render_scale(),\n'
     '        &g_view_renderables);\n'
     '#else\n'
     '    Ogre::Viewport* viewport = m.window->addViewport(m.camera);\n'
     '#endif\n'
     '    viewport->setVisibilityMask(kVisibilityWorld);\n'
     '    m.apply_scheme(viewport);\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '    // The window\'s z-order 0 while composing: the shader generator\'s scheme for the overlays, and\n'
     '    // the background `apply_environment` later sets to the fog on every window viewport, which\n'
     '    // the composer hands on to the scene texture each frame. fit_camera_to_window() below reads\n'
     '    // its size, the window\'s, so the camera keeps the screen\'s aspect.\n'
     '    if (Ogre::Viewport* present = frame_composer::present_viewport()) m.apply_scheme(present);\n'
     '#endif\n')

# Every shutdown (restart()'s for New Game and Exit to Title included) releases the window's
# viewports here before Root goes: the composer's texture, scene and viewport with the gamma's.
edit("src/render/display_gamma.cpp",
     '#include "core/settings_menu.h"\n',
     '#include "core/settings_menu.h"\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '#include "render/frame_composer.h"\n'
     '#endif\n')

edit("src/render/display_gamma.cpp",
     'void DisplayGamma::destroy() {\n'
     '    if (window_ != nullptr) {\n',
     'void DisplayGamma::destroy() {\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '    // The composed frame\'s (render/frame_composer.h): Renderer::shutdown comes through here\n'
     '    // before Root goes, the texture is let go while the GL context is still there.\n'
     '    frame_composer::destroy();\n'
     '#endif\n'
     '    if (window_ != nullptr) {\n')
