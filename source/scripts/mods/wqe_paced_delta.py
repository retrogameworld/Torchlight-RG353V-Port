"""Pet jitter (2026-12-09), ArkOS only: the game's frame time from the vblanks the frames are shown on.

The user saw the wolf (any companion) move "jittery, as if shaking". Renderer::run() measures each
frame's time with the millisecond timer at the top of the loop, but under the 30 fps lock the frame
is shown on a vblank and the deferred present's vblank wait comes mid-frame (after input, update and
the render-texture passes). So the measured time swings with the work before that wait: 25-41 ms
around 33.3 (device trace, town walk with the speed mods on: sd 3.6 ms, 5.6 ms mean change frame to
frame; 1.8 / 2.7 ms with them all off), while the frames are shown exactly 33.3 ms apart. Every unit
moves by that time, so on screen its step swings 10-20% frame to frame: the pet, which runs beside
the camera-followed hero at another speed, shakes.

Here the loop takes tl_arkos_paced_delta(measured) (arkos/src/platform/arkos/platform_frame.cpp): under
the frame lock, the time between the vblanks of the last two presents (33.3 ms in steady play, 50 ms
after a late frame), else the measured time as before. Game time still follows the wall clock.
Off switch: TL_PACED_DELTA_OFF=1 (the measured time, as before).
"""
from _modlib import edit

RW = "src/render/renderer_world.cpp"

edit(RW,
     "void Renderer::run() {\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "// PORT (RG353V, wqe): platform_frame.cpp; weak so a build without it keeps the measured time.\n"
     "extern \"C\" __attribute__((weak)) float tl_arkos_paced_delta(float measured);\n"
     "#endif\n"
     "\n"
     "void Renderer::run() {\n")

edit(RW,
     "        const float delta = std::min(static_cast<float>(now - last) * 0.001f, 0.1f);\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        // PORT (RG353V, wqe): under the frame lock, how far apart the last two frames were shown\n"
     "        // (vblank stamps), not the clock read here before the deferred present's vblank wait.\n"
     "        const float measured = static_cast<float>(now - last) * 0.001f;\n"
     "        const float delta = std::min(\n"
     "            tl_arkos_paced_delta != nullptr ? tl_arkos_paced_delta(measured) : measured, 0.1f);\n"
     "#else\n"
     "        const float delta = std::min(static_cast<float>(now - last) * 0.001f, 0.1f);\n"
     "#endif\n")
