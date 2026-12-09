// ArkOS (RG353V): the port's GL overlay (overlay.cpp): the volume bar and the on-screen keyboard.
#pragma once

#include <SDL.h>

#include <string>

namespace arkos {

/// Watch the volume buttons (a thread of its own).
void volume_start();

/// The keyboard's input: call once per pad poll. While the character screen types a name
/// (`tl::core::typing()`) the pad drives the keyboard; the game then sees no pad.
void keyboard_poll(SDL_GameController* pad);

/// What the keyboard typed since the last call: characters, '\b' delete, '\r' done, '\x1b' cancel.
std::string keyboard_take();

/// Over the finished frame, before it is presented; w, h: the drawable's size.
void overlay_draw(int w, int h);

}  // namespace arkos
