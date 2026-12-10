// ArkOS (RG353V) input, added by the ArkOS port: the built-in pad through SDL2's game controller
// API (the mapping from the launcher's SDL_GAMECONTROLLERCONFIG, PortMaster's database).
//
// The Xbox 360's buttons by name, as PortMaster's mapping gives them (SDL's A is the RG353V's A, on the
// right; B the bottom, X the top, Y the left - by label, not by place): A interacts and confirms,
// X attacks, B skips (and is a skill slot), Y is the fourth action.
// Start is the console's Start, Select its Back. Select and Start held
// together for a moment ends the program, the handhelds' usual way out.
#include "core/input.h"

#include "core/gamepad.h"
#include "core/log.h"
#include "platform/arkos/overlay.h"

#include <SDL.h>

#include <chrono>
#include <cmath>
#include <cstdint>
#include <string>

extern "C" void tl_arkos_request_quit();  // platform_frame.cpp

namespace tl::core {

namespace {

SDL_GameController* g_pad = nullptr;

SDL_GameController* pad() {
    if (g_pad != nullptr && SDL_GameControllerGetAttached(g_pad)) return g_pad;
    if (g_pad != nullptr) {
        SDL_GameControllerClose(g_pad);
        g_pad = nullptr;
    }
    for (int i = 0; i < SDL_NumJoysticks(); ++i) {
        if (!SDL_IsGameController(i)) continue;
        g_pad = SDL_GameControllerOpen(i);
        if (g_pad != nullptr) {
            TL_LOG_INFO("pad: %s", SDL_GameControllerName(g_pad));
            break;
        }
    }
    return g_pad;
}

bool held(SDL_GameController* p, SDL_GameControllerButton b) {
    return SDL_GameControllerGetButton(p, b) != 0;
}

std::int16_t axis(SDL_GameController* p, SDL_GameControllerAxis a, bool flip) {
    int v = SDL_GameControllerGetAxis(p, a);
    if (flip) v = -v;
    if (v > 32767) v = 32767;
    if (v < -32767) v = -32767;
    return static_cast<std::int16_t>(v);
}

// The triggers past the console's threshold (`kTriggerThreshold`, of 255).
bool trigger(SDL_GameController* p, SDL_GameControllerAxis a) {
    const int v = SDL_GameControllerGetAxis(p, a);  // 0..32767
    return v / 128 > static_cast<int>(kTriggerThreshold);
}

}  // namespace

InputState poll_platform_input() {
    InputState in;
    SDL_GameController* p = pad();
    // A name being typed: the pad drives the on-screen keyboard (overlay.cpp), and the game sees none.
    arkos::keyboard_poll(p);
    // When the keyboard closes (Done, START, cancel), the press that closed it is still down: the game
    // would take it for a new press on the name box and open the box again, empty. So after typing,
    // nothing reaches the game until every button is let go.
    static bool was_typing = false;
    static bool wait_release = false;
    if (typing()) {
        was_typing = true;
        return in;
    }
    if (was_typing) {
        was_typing = false;
        wait_release = true;
    }
    if (p == nullptr) return in;
    if (wait_release) {
        bool any = false;
        for (int b = 0; b < SDL_CONTROLLER_BUTTON_MAX; ++b)
            any = any || SDL_GameControllerGetButton(p, static_cast<SDL_GameControllerButton>(b)) != 0;
        any = any || trigger(p, SDL_CONTROLLER_AXIS_TRIGGERLEFT) || trigger(p, SDL_CONTROLLER_AXIS_TRIGGERRIGHT);
        if (any) return in;
        wait_release = false;
    }

    std::int16_t raw_x = axis(p, SDL_CONTROLLER_AXIS_LEFTX, false);
    std::int16_t raw_y = axis(p, SDL_CONTROLLER_AXIS_LEFTY, true);
    filter_stick(raw_x, raw_y, kLeftStickDeadzone);
    float x = static_cast<float>(raw_x) / kStickMax;
    float y = static_cast<float>(raw_y) / kStickMax;
    in.stick_x = x;
    in.stick_y = y;

    const bool up = held(p, SDL_CONTROLLER_BUTTON_DPAD_UP);
    const bool down = held(p, SDL_CONTROLLER_BUTTON_DPAD_DOWN);
    const bool left = held(p, SDL_CONTROLLER_BUTTON_DPAD_LEFT);
    const bool right = held(p, SDL_CONTROLLER_BUTTON_DPAD_RIGHT);
    if (left) x -= 1.0f, in.dpad_x -= 1.0f;
    if (right) x += 1.0f, in.dpad_x += 1.0f;
    if (down) y -= 1.0f;
    if (up) y += 1.0f;
    const float m = std::sqrt(x * x + y * y);
    if (m > 1.0f) {
        x /= m;
        y /= m;
    }
    in.move_x = x;
    in.move_y = y;

    std::int16_t look_x = axis(p, SDL_CONTROLLER_AXIS_RIGHTX, false);
    std::int16_t look_y = axis(p, SDL_CONTROLLER_AXIS_RIGHTY, true);
    filter_stick(look_x, look_y, kRightStickDeadzone);
    in.zoom = static_cast<float>(look_y) / kStickMax;
    in.look_x = static_cast<float>(look_x) / kStickMax;

    const bool start = held(p, SDL_CONTROLLER_BUTTON_START);
    const bool back = held(p, SDL_CONTROLLER_BUTTON_BACK);

    // Select + Start, held half a second: out of the game (it saves on the way, as on quitting).
    static std::chrono::steady_clock::time_point both_since{};
    if (start && back) {
        const auto now = std::chrono::steady_clock::now();
        if (both_since == std::chrono::steady_clock::time_point{}) both_since = now;
        if (now - both_since > std::chrono::milliseconds(500)) tl_arkos_request_quit();
        return in;  // neither counts on its own while both are down
    }
    both_since = {};

    in.confirm = held(p, SDL_CONTROLLER_BUTTON_A);
    in.attack = held(p, SDL_CONTROLLER_BUTTON_X);
    in.skip = held(p, SDL_CONTROLLER_BUTTON_B);
    in.action_y = held(p, SDL_CONTROLLER_BUTTON_Y);
    in.quit = start;
    in.inventory = back;
    in.menu_prev = trigger(p, SDL_CONTROLLER_AXIS_TRIGGERLEFT);
    in.menu_next = trigger(p, SDL_CONTROLLER_AXIS_TRIGGERRIGHT);
    in.tab_prev = held(p, SDL_CONTROLLER_BUTTON_LEFTSHOULDER);
    in.tab_next = held(p, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER);
    in.map_toggle = held(p, SDL_CONTROLLER_BUTTON_RIGHTSTICK);
    in.fps_toggle = held(p, SDL_CONTROLLER_BUTTON_LEFTSTICK);
    // The D-pad's up and down on the game screen, as on the console: the pet's stance, and
    // the pet to town.
    in.pet_stance = up;
    in.pet_town = down;
    return in;
}

// No system keyboard to open: the name is typed into the game's own box, with the on-screen keyboard
// (overlay.cpp) - as the user's Xbox 360 recomp has one.
bool text_entry(const std::string& title, const std::string& guide, std::string& text,
                unsigned max_chars) {
    (void)title;
    (void)guide;
    (void)max_chars;
    return take_scripted_text(text);
}

bool typing_in_window() { return true; }
std::string take_platform_typed_text() { return arkos::keyboard_take(); }
void set_input_window(std::uintptr_t window) { (void)window; }

}  // namespace tl::core
