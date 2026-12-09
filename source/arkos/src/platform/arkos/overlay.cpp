// ArkOS (RG353V): the port's own overlay, drawn with GLES over the finished frame just before it is presented
// (every GL state OGRE relies on put back), in the game's menu font (osk_font.h):
//  - the volume bar, as NoX Core's (noxsdl/src/volume_osd.cpp): the volume buttons are watched on their input
//    devices (the firmware changes the level; this only shows it) and for 1.5 s a gold-framed panel shows it;
//  - the on-screen keyboard for the hero's and pet's names, as the user's Xbox 360 recomp has: shown while the
//    character screen types a name into its box (`typing_in_window`), driven by the pad (platform_input.cpp).
#include "platform/arkos/overlay.h"

#include "core/input.h"
#include "platform/arkos/osk_font.h"

#include <GLES3/gl3.h>
#include <SDL.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <thread>
#include <vector>

#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <unistd.h>

namespace arkos {

namespace {

// ---- The volume buttons --------------------------------------------------------------------------
constexpr std::uint32_t kShowMs = 1500;
constexpr std::uint32_t kFadeMs = 300;

std::atomic<int> g_level{-1};
std::atomic<std::uint32_t> g_shown{0};
std::atomic<bool> g_stop{false};
std::vector<int> g_fds;
std::thread g_thread;

int mixer_level() {
    for (const char* control : {"Master", "PCM", "Playback"}) {
        const std::string cmd = std::string("amixer sget '") + control + "' 2>/dev/null";
        FILE* p = popen(cmd.c_str(), "r");
        if (!p) continue;
        int level = -1;
        std::array<char, 256> line{};
        while (level < 0 && std::fgets(line.data(), static_cast<int>(line.size()), p)) {
            const std::string s(line.data());
            const auto open = s.find('[');
            const auto pct = s.find("%]", open == std::string::npos ? 0 : open);
            if (open != std::string::npos && pct != std::string::npos && pct > open)
                level = std::atoi(s.c_str() + open + 1);
        }
        pclose(p);
        if (level >= 0) return std::clamp(level, 0, 100);
    }
    return -1;
}

bool has_volume_keys(int fd) {
    std::array<unsigned long, (KEY_MAX + 1 + 8 * sizeof(unsigned long) - 1) / (8 * sizeof(unsigned long))> bits{};
    if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof bits), bits.data()) < 0) return false;
    const auto has = [&](int key) {
        return (bits[static_cast<std::size_t>(key) / (8 * sizeof(unsigned long))] >>
                (key % (8 * sizeof(unsigned long)))) & 1UL;
    };
    return has(KEY_VOLUMEUP) || has(KEY_VOLUMEDOWN);
}

void watch() {
    std::vector<pollfd> polls;
    for (const int fd : g_fds) polls.push_back({fd, POLLIN, 0});
    while (!g_stop) {
        if (poll(polls.data(), polls.size(), 100) <= 0) continue;
        bool pressed = false;
        for (const auto& p : polls) {
            if (!(p.revents & POLLIN)) continue;
            input_event ev{};
            while (read(p.fd, &ev, sizeof ev) == static_cast<ssize_t>(sizeof ev))
                if (ev.type == EV_KEY && (ev.code == KEY_VOLUMEUP || ev.code == KEY_VOLUMEDOWN) && ev.value != 0)
                    pressed = true;
        }
        if (pressed) {
            SDL_Delay(90);  // (the firmware sets the new level first)
            g_level = mixer_level();
            g_shown = SDL_GetTicks();
        }
    }
}

// ---- The on-screen keyboard ------------------------------------------------------------------------
// Five rows of ten columns; the last row's keys span columns (its key for a column: kSpecialAt).
const char* const kRowsUpper[4] = {"1234567890", "ABCDEFGHIJ", "KLMNOPQRST", "UVWXYZ-'.!"};
const char* const kRowsLower[4] = {"1234567890", "abcdefghij", "klmnopqrst", "uvwxyz-'.!"};
enum Special { kShift, kSpace, kDelete, kDone };
const int kSpecialStart[4] = {0, 2, 6, 8};
const int kSpecialSpan[4] = {2, 4, 2, 2};
int special_at(int col) {
    for (int k = 3; k >= 0; --k)
        if (col >= kSpecialStart[k]) return k;
    return 0;
}

struct Keyboard {
    bool active = false;
    bool lower = false;
    int row = 1, col = 0;
    std::string out;
    // auto-repeat of a held direction
    int held_dir = -1;
    std::uint32_t held_since = 0, last_repeat = 0;
    bool prev[16] = {};
} g_osk;

void press_key() {
    if (g_osk.row < 4) {
        g_osk.out += (g_osk.lower ? kRowsLower : kRowsUpper)[g_osk.row][g_osk.col];
        return;
    }
    switch (special_at(g_osk.col)) {
        case kShift: g_osk.lower = !g_osk.lower; break;
        case kSpace: g_osk.out += ' '; break;
        case kDelete: g_osk.out += '\b'; break;
        case kDone: g_osk.out += '\r'; break;
    }
}

void move(int dir) {  // 0 up, 1 down, 2 left, 3 right
    if (dir == 0) g_osk.row = (g_osk.row + 4) % 5;
    if (dir == 1) g_osk.row = (g_osk.row + 1) % 5;
    if (g_osk.row == 4) {
        int k = special_at(g_osk.col);
        if (dir == 2) k = (k + 3) % 4;
        if (dir == 3) k = (k + 1) % 4;
        g_osk.col = kSpecialStart[k];
    } else {
        if (dir == 2) g_osk.col = (g_osk.col + 9) % 10;
        if (dir == 3) g_osk.col = (g_osk.col + 1) % 10;
    }
}

// ---- GL ------------------------------------------------------------------------------------------
GLuint g_program = 0, g_vao = 0, g_vbo = 0, g_font = 0;
GLint g_colour = -1, g_textured = -1, g_sampler = -1;
int g_w = 640, g_h = 480;
float g_alpha = 1.0f;

GLuint compile(GLenum type, const char* src) {
    GLuint s = glCreateShader(type);
    glShaderSource(s, 1, &src, nullptr);
    glCompileShader(s);
    return s;
}

bool make_program() {
    if (g_program) return true;
    const char* vs =
        "#version 100\nattribute vec4 p;\nvarying vec2 uv;\n"
        "void main(){uv=p.zw;gl_Position=vec4(p.xy,0.0,1.0);}\n";
    const char* fs =
        "#version 100\nprecision mediump float;\nuniform vec4 c;\nuniform float t;\nuniform sampler2D f;\n"
        "varying vec2 uv;\nvoid main(){float a=t>0.5?texture2D(f,uv).r:1.0;gl_FragColor=vec4(c.rgb,c.a*a);}\n";
    g_program = glCreateProgram();
    glAttachShader(g_program, compile(GL_VERTEX_SHADER, vs));
    glAttachShader(g_program, compile(GL_FRAGMENT_SHADER, fs));
    glBindAttribLocation(g_program, 0, "p");
    glLinkProgram(g_program);
    GLint ok = 0;
    glGetProgramiv(g_program, GL_LINK_STATUS, &ok);
    if (!ok) {
        glDeleteProgram(g_program);
        g_program = 0;
        return false;
    }
    g_colour = glGetUniformLocation(g_program, "c");
    g_textured = glGetUniformLocation(g_program, "t");
    g_sampler = glGetUniformLocation(g_program, "f");
    glGenVertexArrays(1, &g_vao);
    glGenBuffers(1, &g_vbo);
    glGenTextures(1, &g_font);
    glBindTexture(GL_TEXTURE_2D, g_font);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_LUMINANCE, osk_font::kAtlasW, osk_font::kAtlasH, 0, GL_LUMINANCE,
                 GL_UNSIGNED_BYTE, osk_font::kAtlas);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    return true;
}

void quad(float x, float y, float w, float h, float u0, float v0, float u1, float v1) {
    const float x0 = x / g_w * 2 - 1, x1 = (x + w) / g_w * 2 - 1;
    const float y0 = 1 - y / g_h * 2, y1 = 1 - (y + h) / g_h * 2;
    const float v[24] = {x0, y0, u0, v0, x1, y0, u1, v0, x0, y1, u0, v1,
                         x1, y0, u1, v0, x1, y1, u1, v1, x0, y1, u0, v1};
    glBufferData(GL_ARRAY_BUFFER, sizeof v, v, GL_STREAM_DRAW);
    glDrawArrays(GL_TRIANGLES, 0, 6);
}

void fill(float x, float y, float w, float h, int r, int g, int b, int a) {
    glUniform1f(g_textured, 0.0f);
    glUniform4f(g_colour, r / 255.0f, g / 255.0f, b / 255.0f, a / 255.0f * g_alpha);
    quad(x, y, w, h, 0, 0, 0, 0);
}

void frame(float x, float y, float w, float h, float t, int r, int g, int b) {
    fill(x, y, w, t, r, g, b, 255);
    fill(x, y + h - t, w, t, r, g, b, 255);
    fill(x, y, t, h, r, g, b, 255);
    fill(x + w - t, y, t, h, r, g, b, 255);
}

float text_width(const std::string& s, float scale) {
    float w = 0;
    for (unsigned char c : s)
        if (c >= 32 && c < 127) w += osk_font::kGlyphs[c - 32][2] * scale;
    return w;
}

// `y` is the top of the line; the font's cell is kCellH tall at `scale` 1.
void text(const std::string& s, float x, float y, float scale, int r, int g, int b) {
    glUniform1f(g_textured, 1.0f);
    glUniform4f(g_colour, r / 255.0f, g / 255.0f, b / 255.0f, g_alpha);
    for (unsigned char c : s) {
        if (c < 32 || c >= 127) continue;
        const auto& gl = osk_font::kGlyphs[c - 32];
        const float cw = static_cast<float>(gl[2] + 1), ch = static_cast<float>(osk_font::kCellH - 1);
        if (c != ' ')
            quad(x, y, cw * scale, ch * scale, static_cast<float>(gl[0] - 1) / osk_font::kAtlasW,
                 static_cast<float>(gl[1] - 1) / osk_font::kAtlasH, static_cast<float>(gl[0] - 1 + cw) / osk_font::kAtlasW,
                 static_cast<float>(gl[1] - 1 + ch) / osk_font::kAtlasH);
        x += gl[2] * scale;
    }
}

void draw_volume(float s) {
    const std::uint32_t shown = g_shown.load();
    const int level = g_level.load();
    if (shown == 0 || level < 0) return;
    const std::uint32_t age = SDL_GetTicks() - shown;
    if (age >= kShowMs) return;
    g_alpha = age + kFadeMs > kShowMs ? static_cast<float>(kShowMs - age) / kFadeMs : 1.0f;
    const float pw = 236 * s, ph = 30 * s;
    const float px = std::round((g_w - pw) / 2), py = std::round(14 * s);
    fill(px, py, pw, ph, 8, 6, 4, 225);
    const float t = std::max(1.0f, std::round(1.5f * s));
    frame(px, py, pw, ph, t, 230, 165, 65);
    fill(px + t, py + t, pw - 2 * t, std::max(1.0f, s), 120, 82, 28, 255);
    const float ts = 0.62f * s;
    const float ty = py + (ph - osk_font::kCellH * ts) / 2;
    text("Volume", px + 8 * s, ty, ts, 230, 165, 65);
    char pct[16];
    std::snprintf(pct, sizeof pct, "%d%%", level);
    text(pct, px + pw - 8 * s - text_width(pct, ts), ty, ts, 240, 220, 170);
    constexpr int kSegments = 20;
    const float bx = px + 58 * s, bw = pw - 58 * s - 44 * s, by = py + 10 * s, bh = 10 * s;
    const float seg = bw / kSegments;
    const int lit = static_cast<int>(std::lround(level * kSegments / 100.0));
    for (int i = 0; i < kSegments; ++i) {
        const float x = bx + i * seg;
        if (i < lit) fill(x, by, seg - std::max(1.0f, s), bh, 240, 180, 42, 255);
        else fill(x, by, seg - std::max(1.0f, s), bh, 60, 44, 20, 200);
    }
    g_alpha = 1.0f;
}

// Test switches: TL_OSK_TEST=1 shows the keyboard on any screen; TL_OVERLAY_SHOT=<file.ppm> saves the
// 600th frame with the overlay on it.
bool osk_test() {
    static const bool on = std::getenv("TL_OSK_TEST") != nullptr;
    return on;
}

void draw_keyboard(float s) {
    if (!g_osk.active && !tl::core::typing() && !osk_test()) return;
    // On the right half: the character screen's name boxes are in its left panel, and stay in view.
    const float kw = 34 * s, kh = 28 * s, gap = 3 * s;
    const float pw = 10 * kw + 9 * gap + 24 * s, ph = 5 * kh + 4 * gap + 48 * s;
    const float px = std::round(g_w - pw - 8 * s), py = std::round((g_h - ph) / 2 + 20 * s);
    fill(px, py, pw, ph, 10, 7, 4, 235);
    frame(px, py, pw, ph, std::max(1.0f, std::round(1.5f * s)), 230, 165, 65);
    const float ox = px + 12 * s, oy = py + 12 * s;
    const float ts = 0.72f * s;
    for (int r = 0; r < 5; ++r) {
        if (r < 4) {
            for (int c = 0; c < 10; ++c) {
                const bool on = g_osk.row == r && g_osk.col == c;
                const float x = ox + c * (kw + gap), y = oy + r * (kh + gap);
                fill(x, y, kw, kh, on ? 240 : 52, on ? 180 : 38, on ? 42 : 20, 255);
                const std::string k(1, (g_osk.lower ? kRowsLower : kRowsUpper)[r][c]);
                text(k, x + (kw - text_width(k, ts)) / 2, y + (kh - osk_font::kCellH * ts) / 2, ts,
                     on ? 20 : 240, on ? 12 : 220, on ? 4 : 170);
            }
        } else {
            static const char* const labels[4] = {"abc", "Space", "Delete", "Done"};
            for (int k = 0; k < 4; ++k) {
                const bool on = g_osk.row == 4 && special_at(g_osk.col) == k;
                const float x = ox + kSpecialStart[k] * (kw + gap), y = oy + 4 * (kh + gap);
                const float w = kSpecialSpan[k] * kw + (kSpecialSpan[k] - 1) * gap;
                fill(x, y, w, kh, on ? 240 : 70, on ? 180 : 50, on ? 42 : 24, 255);
                const std::string l = k == 0 ? (g_osk.lower ? "ABC" : "abc") : labels[k];
                text(l, x + (w - text_width(l, ts)) / 2, y + (kh - osk_font::kCellH * ts) / 2, ts,
                     on ? 20 : 240, on ? 12 : 220, on ? 4 : 170);
            }
        }
    }
    // What the buttons do, with the RG353V's letters.
    const std::string hint = "B type   Y delete   X abc   START done   A cancel";
    const float hs = 0.52f * s;
    text(hint, px + (pw - text_width(hint, hs)) / 2, py + ph - 20 * s, hs, 230, 165, 65);
}

}  // namespace

void volume_start() {
    for (int i = 0; i < 32; ++i) {
        const std::string path = "/dev/input/event" + std::to_string(i);
        const int fd = open(path.c_str(), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        if (has_volume_keys(fd)) g_fds.push_back(fd);
        else close(fd);
    }
    std::fprintf(stderr, "volume bar: watching %zu input device(s) with volume buttons\n", g_fds.size());
    if (!g_fds.empty()) g_thread = std::thread(watch);
}

void keyboard_poll(SDL_GameController* pad) {
    const bool typing = tl::core::typing();
    if (typing && !g_osk.active) {  // a name begins: from the top, upper case
        g_osk = Keyboard{};
        g_osk.active = true;
        // the buttons already held (the press that opened the box) count as held
        for (int b = 0; b < 16; ++b)
            g_osk.prev[b] = SDL_GameControllerGetButton(pad, static_cast<SDL_GameControllerButton>(b)) != 0;
        return;
    }
    if (!typing) {
        g_osk.active = false;
        return;
    }
    bool now[16];
    for (int b = 0; b < 16; ++b)
        now[b] = pad != nullptr && SDL_GameControllerGetButton(pad, static_cast<SDL_GameControllerButton>(b)) != 0;
    const auto edge = [&](SDL_GameControllerButton b) { return now[b] && !g_osk.prev[b]; };
    if (edge(SDL_CONTROLLER_BUTTON_A)) press_key();
    if (edge(SDL_CONTROLLER_BUTTON_X)) g_osk.out += '\b';
    if (edge(SDL_CONTROLLER_BUTTON_Y)) g_osk.lower = !g_osk.lower;
    if (edge(SDL_CONTROLLER_BUTTON_START)) g_osk.out += '\r';
    if (edge(SDL_CONTROLLER_BUTTON_B)) g_osk.out += '\x1b';

    // Directions: the D-pad or the left stick, repeating while held.
    int dir = -1;
    const int sx = pad ? SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTX) : 0;
    const int sy = pad ? SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTY) : 0;
    if (now[SDL_CONTROLLER_BUTTON_DPAD_UP] || sy < -20000) dir = 0;
    else if (now[SDL_CONTROLLER_BUTTON_DPAD_DOWN] || sy > 20000) dir = 1;
    else if (now[SDL_CONTROLLER_BUTTON_DPAD_LEFT] || sx < -20000) dir = 2;
    else if (now[SDL_CONTROLLER_BUTTON_DPAD_RIGHT] || sx > 20000) dir = 3;
    const std::uint32_t t = SDL_GetTicks();
    if (dir != g_osk.held_dir) {
        g_osk.held_dir = dir;
        g_osk.held_since = g_osk.last_repeat = t;
        if (dir >= 0) move(dir);
    } else if (dir >= 0 && t - g_osk.held_since > 350 && t - g_osk.last_repeat > 90) {
        g_osk.last_repeat = t;
        move(dir);
    }
    for (int b = 0; b < 16; ++b) g_osk.prev[b] = now[b];
}

std::string keyboard_take() {
    std::string s;
    s.swap(g_osk.out);
    return s;
}

void overlay_draw(int w, int h) {
    const bool volume = g_shown.load() != 0 && SDL_GetTicks() - g_shown.load() < kShowMs;
    static int frames = 0;
    static const char* shot = std::getenv("TL_OVERLAY_SHOT");
    static const int shot_frame = std::getenv("TL_OVERLAY_SHOT_FRAME") ? std::atoi(std::getenv("TL_OVERLAY_SHOT_FRAME")) : 600;
    // TL_OVERLAY_SHOT_EVERY=N (test): a frame every N presents from shot_frame on, each to <shot>.<frame>.ppm.
    static const int shot_every = std::getenv("TL_OVERLAY_SHOT_EVERY") ? std::atoi(std::getenv("TL_OVERLAY_SHOT_EVERY")) : 0;
    ++frames;
    const bool shoot = shot != nullptr &&
                       (frames == shot_frame || (shot_every > 0 && frames > shot_frame && (frames - shot_frame) % shot_every == 0));
    char shot_name[256];
    if (shoot) {
        if (shot_every > 0) std::snprintf(shot_name, sizeof shot_name, "%s.%05d.ppm", shot, frames);
        else std::snprintf(shot_name, sizeof shot_name, "%s", shot);
    }
    if (!volume && !g_osk.active && !tl::core::typing() && !osk_test() && !shoot) return;
    g_w = w;
    g_h = h;

    // What OGRE has set, to put back.
    GLint program, vao, vbo, fbo, viewport[4], src_rgb, dst_rgb, src_a, dst_a, texture, active, sampler, align;
    glGetIntegerv(GL_CURRENT_PROGRAM, &program);
    glGetIntegerv(GL_VERTEX_ARRAY_BINDING, &vao);
    glGetIntegerv(GL_ARRAY_BUFFER_BINDING, &vbo);
    glGetIntegerv(GL_FRAMEBUFFER_BINDING, &fbo);
    glGetIntegerv(GL_VIEWPORT, viewport);
    glGetIntegerv(GL_BLEND_SRC_RGB, &src_rgb);
    glGetIntegerv(GL_BLEND_DST_RGB, &dst_rgb);
    glGetIntegerv(GL_BLEND_SRC_ALPHA, &src_a);
    glGetIntegerv(GL_BLEND_DST_ALPHA, &dst_a);
    glGetIntegerv(GL_ACTIVE_TEXTURE, &active);
    glActiveTexture(GL_TEXTURE0);
    glGetIntegerv(GL_TEXTURE_BINDING_2D, &texture);
    glGetIntegerv(GL_SAMPLER_BINDING, &sampler);
    glGetIntegerv(GL_UNPACK_ALIGNMENT, &align);
    const GLboolean blend = glIsEnabled(GL_BLEND), depth = glIsEnabled(GL_DEPTH_TEST),
                    scissor = glIsEnabled(GL_SCISSOR_TEST), cull = glIsEnabled(GL_CULL_FACE),
                    stencil = glIsEnabled(GL_STENCIL_TEST);
    GLboolean colour_mask[4];
    glGetBooleanv(GL_COLOR_WRITEMASK, colour_mask);

    if (make_program()) {
        glBindFramebuffer(GL_FRAMEBUFFER, 0);
        glViewport(0, 0, w, h);
        glDisable(GL_DEPTH_TEST);
        glDisable(GL_SCISSOR_TEST);
        glDisable(GL_CULL_FACE);
        glDisable(GL_STENCIL_TEST);
        glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        glEnable(GL_BLEND);
        glBlendFuncSeparate(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
        glUseProgram(g_program);
        glBindSampler(0, 0);
        glBindTexture(GL_TEXTURE_2D, g_font);
        glUniform1i(g_sampler, 0);
        glBindVertexArray(g_vao);
        glBindBuffer(GL_ARRAY_BUFFER, g_vbo);
        glEnableVertexAttribArray(0);
        glVertexAttribPointer(0, 4, GL_FLOAT, GL_FALSE, 0, nullptr);

        const float s = std::max(1.0f, std::min(w / 640.0f, h / 480.0f));
        draw_keyboard(s);
        draw_volume(s);
        if (shoot) {
            std::vector<unsigned char> px(static_cast<size_t>(w) * h * 4);
            glReadPixels(0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE, px.data());
            if (FILE* f = std::fopen(shot_name, "wb")) {
                std::fprintf(f, "P6\n%d %d\n255\n", w, h);
                for (int y = h - 1; y >= 0; --y)
                    for (int x = 0; x < w; ++x) std::fwrite(&px[(static_cast<size_t>(y) * w + x) * 4], 1, 3, f);
                std::fclose(f);
            }
        }

        glDisableVertexAttribArray(0);
    }

    // Back as OGRE left it.
    glBindVertexArray(static_cast<GLuint>(vao));
    glBindBuffer(GL_ARRAY_BUFFER, static_cast<GLuint>(vbo));
    glUseProgram(static_cast<GLuint>(program));
    glBindFramebuffer(GL_FRAMEBUFFER, static_cast<GLuint>(fbo));
    glViewport(viewport[0], viewport[1], viewport[2], viewport[3]);
    glBlendFuncSeparate(src_rgb, dst_rgb, src_a, dst_a);
    glBindTexture(GL_TEXTURE_2D, static_cast<GLuint>(texture));
    glBindSampler(0, static_cast<GLuint>(sampler));
    glActiveTexture(static_cast<GLenum>(active));
    glPixelStorei(GL_UNPACK_ALIGNMENT, align);
    if (blend) glEnable(GL_BLEND); else glDisable(GL_BLEND);
    if (depth) glEnable(GL_DEPTH_TEST);
    if (scissor) glEnable(GL_SCISSOR_TEST);
    if (cull) glEnable(GL_CULL_FACE);
    if (stencil) glEnable(GL_STENCIL_TEST);
    glColorMask(colour_mask[0], colour_mask[1], colour_mask[2], colour_mask[3]);
}

}  // namespace arkos
