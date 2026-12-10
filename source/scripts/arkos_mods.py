#!/usr/bin/env python3
"""The ArkOS port's changes to Torchlight Rekindled and its OGRE, applied to a checkout after the
project's own `scripts/apply_patches.py`. Each change is a plain text edit that must find its
anchor exactly once (or be already applied), so a moved upstream line stops the build loudly.

The new files (OGRE's ArkOS EGL backend, src/platform/arkos, cmake/arkos.cmake) are copied over the
checkout from arkos/ by the build script before this runs.

usage: arkos_mods.py <checkout>
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(sys.argv[1])
changed = 0


def edit(rel, old, new, count=1):
    """Replace `old` with `new` in ROOT/rel; `old` must occur `count` times unless already done."""
    global changed
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    if new in text and old not in text:
        return
    found = text.count(old)
    if found != count:
        sys.exit(f"arkos_mods: {rel}: expected {count} of {old!r}, found {found}")
    path.write_text(text.replace(old, new), encoding="utf-8")
    changed += 1


def edit_all(rel, old, new):
    """Replace every `old` (at least one, unless already done)."""
    global changed
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    if old not in text:
        if new in text:
            return
        sys.exit(f"arkos_mods: {rel}: {old!r} not found")
    path.write_text(text.replace(old, new), encoding="utf-8")
    changed += 1


# --- OGRE: the ArkOS EGL backend --------------------------------------------------------------
edit("external/ogre/RenderSystems/GLSupport/CMakeLists.txt",
     "elseif (EMSCRIPTEN)\n",
     "elseif (OGRE_EGL_ARKOS)\n"
     "  # ArkOS: SDL2's KMSDRM screen and GLES context, adopted (EGL/ArkOS). No window system.\n"
     "  file(GLOB PLATFORM_HEADERS \"include/EGL/ArkOS/*.h\" \"include/EGL/*.h\")\n"
     "  file(GLOB PLATFORM_SOURCES \"src/EGL/ArkOS/*.cpp\" \"src/EGL/*.cpp\")\n"
     "  set(NATIVE_INCLUDES\n"
     "      ${CMAKE_CURRENT_SOURCE_DIR}/include/EGL\n"
     "      ${CMAKE_CURRENT_SOURCE_DIR}/include/EGL/ArkOS)\n"
     "  set(PLATFORM_LIBS ${EGL_LIBRARIES})\n"
     "elseif (EMSCRIPTEN)\n")

edit("external/ogre/RenderSystems/GLSupport/include/EGL/OgreEGLSupport.h",
     "#if defined(__SWITCH__)\n",
     "#if defined(OGRE_EGL_ARKOS)\n"
     "// ArkOS: no X11 and no Wayland; EGL's native types are plain pointers.\n"
     "#ifndef EGL_NO_X11\n#define EGL_NO_X11\n#endif\n"
     "#ifndef MESA_EGL_NO_X11_HEADERS\n#define MESA_EGL_NO_X11_HEADERS\n#endif\n"
     "#elif defined(__SWITCH__)\n")

edit("external/ogre/RenderSystems/GLSupport/src/EGL/OgreEGLSupport.cpp",
     "    EGLDisplay EGLSupport::getGLDisplay(void)\n    {\n",
     "    EGLDisplay EGLSupport::getGLDisplay(void)\n    {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        // SDL's display, taken in ArkOSEGLSupport's constructor; never a second one.\n"
     "        if (mGLDisplay) return mGLDisplay;\n"
     "#endif\n")

# The Switch build's GLES2 speed-ups, which the RG353V's Mali takes as well: sampler state written into a texture only
# when it changes (0020), the textures' real mipmap count (0018), empty overlay elements skipped (0021).
for rel in ("external/ogre/RenderSystems/GLES2/include/OgreGLES2Texture.h",
            "external/ogre/RenderSystems/GLES2/include/OgreGLES2RenderSystem.h",
            "external/ogre/RenderSystems/GLES2/src/OgreGLES2RenderSystem.cpp",
            "external/ogre/RenderSystems/GLES2/src/OgreGLES2Texture.cpp",
            "external/ogre/Components/Overlay/src/OgreOverlayElement.cpp"):
    edit_all(rel, "#ifdef __SWITCH__", "#if defined(__SWITCH__) || defined(OGRE_EGL_ARKOS)")

# No window system on ArkOS: OGRE must not require X11 (nor look for Wayland).
edit("external/ogre/CMake/Dependencies.cmake",
     "if (UNIX AND NOT APPLE AND NOT ANDROID AND NOT EMSCRIPTEN)\n  find_package(PkgConfig)",
     "if (UNIX AND NOT APPLE AND NOT ANDROID AND NOT EMSCRIPTEN AND NOT OGRE_EGL_ARKOS)\n  find_package(PkgConfig)")

# --- The engine: an `arkos` platform beside switch/android/ios/desktop ---------------------------
edit("CMakeLists.txt",
     "if(NINTENDO_SWITCH)\n    set(TL_PLATFORM switch)\n",
     "if(TL_ARKOS)\n    set(TL_PLATFORM arkos)\nelseif(NINTENDO_SWITCH)\n    set(TL_PLATFORM switch)\n")
edit("CMakeLists.txt",
     "if(NINTENDO_SWITCH)\n    target_compile_definitions(tl_core PUBLIC TL_PLATFORM_SWITCH=1 _GNU_SOURCE)\n",
     "if(TL_ARKOS)\n"
     "    # ArkOS: SDL2 for the screen, the pad and the window's events; ALSA for the sound\n"
     "    # (the desktop's own Linux mixer output, platform/desktop/platform_audio.cpp).\n"
     "    target_compile_definitions(tl_core PUBLIC TL_PLATFORM_ARKOS=1 _GNU_SOURCE)\n"
     "    target_sources(tl_core PRIVATE src/platform/desktop/platform_audio.cpp\n"
     "        src/platform/desktop/platform_log.cpp src/platform/desktop/platform_profiler.cpp)\n"
     "    target_include_directories(tl_core PUBLIC ${CMAKE_SYSROOT}/usr/include/SDL2)\n"
     "    find_package(Threads REQUIRED)\n"
     "    target_link_libraries(tl_core PUBLIC SDL2 GLESv2 asound Threads::Threads dl)\n"
     "elseif(NINTENDO_SWITCH)\n"
     "    target_compile_definitions(tl_core PUBLIC TL_PLATFORM_SWITCH=1 _GNU_SOURCE)\n")
# The tools and tests are the desktop's.
edit("CMakeLists.txt",
     "if(NOT NINTENDO_SWITCH AND NOT ANDROID AND NOT (APPLE_IOS",
     "if(NOT TL_ARKOS AND NOT NINTENDO_SWITCH AND NOT ANDROID AND NOT (APPLE_IOS")

# Wherever the source means "a GLES device" (GLES2 plugin, depth bits, device build), ArkOS is one.
GLES_ANY = "defined(TL_PLATFORM_SWITCH) || defined(TL_PLATFORM_ANDROID) || defined(TL_PLATFORM_IOS)"
GLES_ANY2 = "defined(TL_PLATFORM_ANDROID) || defined(TL_PLATFORM_SWITCH) || defined(TL_PLATFORM_IOS)"
NOT_GLES = "!defined(TL_PLATFORM_SWITCH) && !defined(TL_PLATFORM_ANDROID) && !defined(TL_PLATFORM_IOS)"
for rel in ["src/render/renderer_impl.h", "src/render/renderer.cpp", "src/render/gl_thread.cpp",
            "src/render/renderer_world.cpp", "src/main.cpp"]:
    text = (ROOT / rel).read_text(encoding="utf-8")
    if GLES_ANY in text:
        edit_all(rel, GLES_ANY, GLES_ANY + " || defined(TL_PLATFORM_ARKOS)")
for rel in ["src/render/depth_buffer.cpp"]:
    edit_all(rel, GLES_ANY2, GLES_ANY2 + " || defined(TL_PLATFORM_ARKOS)")
for rel in ["src/render/renderer.cpp", "src/render/renderer_window.cpp"]:
    edit_all(rel, NOT_GLES, NOT_GLES + " && !defined(TL_PLATFORM_ARKOS)")
# The double-appended guard if run twice is prevented by edit_all's "already done" check only when
# the old text is gone; GLES_ANY stays a substring of the new text, so guard explicitly:
for rel in ["src/render/renderer_impl.h", "src/render/renderer.cpp", "src/render/gl_thread.cpp",
            "src/render/renderer_world.cpp", "src/main.cpp", "src/render/depth_buffer.cpp",
            "src/render/renderer_window.cpp"]:
    text = (ROOT / rel).read_text(encoding="utf-8")
    fixed = re.sub(r"( \|\| defined\(TL_PLATFORM_ARKOS\))+", " || defined(TL_PLATFORM_ARKOS)", text)
    fixed = re.sub(r"( && !defined\(TL_PLATFORM_ARKOS\))+", " && !defined(TL_PLATFORM_ARKOS)", fixed)
    if fixed != text:
        (ROOT / rel).write_text(fixed, encoding="utf-8")

edit("src/main.cpp",
     "#elif defined(TL_PLATFORM_IOS)\nconstexpr const char* kBuildName = \"ios\";\n",
     "#elif defined(TL_PLATFORM_IOS)\nconstexpr const char* kBuildName = \"ios\";\n"
     "#elif defined(TL_PLATFORM_ARKOS)\nconstexpr const char* kBuildName = \"arkos\";\n")

# Sharper textures at an angle: trilinear with 4x anisotropic filtering for every texture the game leaves at
# OGRE's default (bilinear, point mipmaps); the light maps keep their own settings. Cheap on the Mali at 640x480.
edit("src/render/renderer.cpp",
     "    tl::core::platform_window_params(params);\n",
     "    tl::core::platform_window_params(params);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    Ogre::MaterialManager::getSingleton().setDefaultTextureFiltering(Ogre::TFO_ANISOTROPIC);\n"
     "    Ogre::MaterialManager::getSingleton().setDefaultAnisotropy(4);\n"
     "#endif\n")

# The main menu's highlight moving plays the game's navigate sound (menunavigate.wav), as the console's
# menus do; the port's main menu moved silently. (The highlight is the menu's `selected_`: `focused_row()` is
# -1 for every button but the editor's floor steps, so comparing it never heard a move - fixed 2026-12-09.)
edit("src/render/menu.h",
     "    int focused_row() const {\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    int tl_highlight() const { return selected_; }  // (the main menu's navigate sound, renderer_session)\n"
     "#endif\n"
     "    int focused_row() const {\n")
for old in ("            action = m.menu.update(m.menu.with_pointer(input));\n",
            "        action = m.menu.update(m.menu.with_pointer(tl::core::poll_input()));\n"):
    indent = old[:len(old) - len(old.lstrip())]
    edit("src/render/renderer_session.cpp", old,
         "#if defined(TL_PLATFORM_ARKOS)\n"
         + indent + "{\n"
         + indent + "    const int focus_was = m.menu.tl_highlight();\n"
         + old.replace(indent, indent + "    ", 1)
         + indent + "    if (action == MenuAction::None && m.menu.tl_highlight() != focus_was)\n"
         + indent + "        m.play_ui(tl::core::InterfaceSound::Navigate);\n"
         + indent + "}\n"
         + "#else\n" + old + "#endif\n")

# A device build lays the game out for the screen SDL found (640x480 on the RG353V).
edit("src/main.cpp",
     "#if defined(__SWITCH2__)\nextern \"C\" void tl_switch2_screen_size(unsigned* width, unsigned* height);"
     "  // platform_frame.cpp\n#endif\n",
     "#if defined(__SWITCH2__)\nextern \"C\" void tl_switch2_screen_size(unsigned* width, unsigned* height);"
     "  // platform_frame.cpp\n#endif\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "extern \"C\" void tl_arkos_screen_size(unsigned* width, unsigned* height);  // platform_frame.cpp\n"
     "#endif\n")
edit("src/main.cpp",
     "    tl_switch2_screen_size(&o.width, &o.height);\n#endif\n",
     "    tl_switch2_screen_size(&o.width, &o.height);\n#endif\n"
     "#if defined(TL_PLATFORM_ARKOS)\n    tl_arkos_screen_size(&o.width, &o.height);\n#endif\n")

print(f"arkos_mods: {changed} edits")
