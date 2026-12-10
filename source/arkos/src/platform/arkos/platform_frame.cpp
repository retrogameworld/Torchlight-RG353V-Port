// ArkOS (RG353V) frame glue, added by the ArkOS port: SDL2's KMSDRM screen and GLES context,
// which OGRE adopts (its ArkOS EGL backend), the window's events, and the device's clocks.
//
// SDL is brought up the first time anything asks for it - the screen's size, which main.cpp's
// device defaults ask for before the renderer exists - because OGRE's GLES2 render system takes
// the EGL display that is current when it is made.
#include "core/platform.h"

#include "core/log.h"
#include "core/perf_tuning.h"
#include "platform/arkos/overlay.h"

#include <GLES3/gl3.h>
#include <SDL.h>
// SDL_syswm.h would pull in X11's headers (the sysroot's SDL is built with X11, the sysroot has no
// X11): only the KMSDRM member of its info union is read, and the union is padded to a fixed size
// (`dummy[64]`), so leaving the X11 member out changes nothing in its layout.
#undef SDL_VIDEO_DRIVER_X11
#include <SDL_syswm.h>

#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

#include <drm/drm.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <unistd.h>

// OGRE's ArkOS EGL backend calls these (OgreArkOSEGLWindow.h).
extern "C" void (*ogre_arkos_present)(void);
extern "C" void (*ogre_arkos_make_current)(void);

namespace {

SDL_Window* g_window = nullptr;
SDL_GLContext g_context = nullptr;
int g_width = 640;
int g_height = 480;
bool g_quit = false;

}  // namespace


extern "C" void tl_arkos_profile_start();  // profiler.cpp
extern "C" void tl_arkos_profile_poll();   // profiler.cpp

namespace {

// ---- The frame's pacing and the swap's timing (docs/PERF.md, stages 0.1 and 1.1) ----
//
// SDL's KMSDRM swap: eglSwapBuffers, then a page flip queued for the next vblank; the next swap first
// waits for that flip. So a swap interval of 1 presents at most once a vblank, and SDL's KMSDRM takes
// only intervals 0 and 1. config.txt `frame_lock=30` (tl::perf::frame_lock()) presents every 2nd
// vblank: through the driver if it takes swap interval 2, otherwise by waiting for the vblank here
// (DRM_IOCTL_WAIT_VBLANK on SDL's DRM device) before the swap. `frame_lock=60`: every vblank (swap
// interval 1). Either way the vblank paces the frame, so the game's own `fps_limit` sleep is skipped
// (platform_sleep_until). `frame_lock=0` (the default): as before.
//
// Every ~5 s a line on stderr: "swap: wall X ms, cpu Y ms, over N frames; ..." - the swap's wall
// time against the render thread's CPU time in it (a wall far above the CPU is waiting: the GPU or
// the flip), the present-to-present time, and the vblanks between presents. TL_SWAP_FINISH=1 does a
// glFinish() before the swap, timed apart (the GPU's work left at the end of the frame).

enum class LockMode { Off, Vsync, Driver, Manual };

struct Pacing {
    // The vblank counter (DRM): SDL's device, the active CRTC's pipe.
    bool vblank_tried = false;
    int drm_fd = -1;
    bool own_fd = false;
    int pipe = 0;
    uint32_t pipe_bits = 0;
    bool have_seq = false;
    uint32_t last_seq = 0;  // the vblank count read right after the last swap
    int64_t last_seq_ns = 0;  // that vblank's kernel time stamp
    // tl_arkos_paced_delta(): the present it last measured from.
    bool paced_have = false;
    uint32_t paced_seq = 0;
    int64_t paced_ns = 0;
    // The lock.
    int lock = 0;      // config.txt frame_lock
    int interval = 1;  // vblanks a present
    LockMode mode = LockMode::Off;
    bool finish = false;  // TL_SWAP_FINISH=1
    int64_t last_swap_end = 0;
};
Pacing g_pacing;

// The 5 s window's sums.
struct SwapStats {
    int64_t start = 0;
    unsigned frames = 0;
    int64_t swap_wall = 0, swap_cpu = 0, finish_wall = 0, finish_cpu = 0, wait_wall = 0;
    int64_t frame_sum = 0, frame_max = 0;
    unsigned frame_count = 0;
    uint64_t vblank_sum = 0;
    unsigned vblank_frames = 0;
    unsigned vblank_hist[5] = {};  // vblanks between presents: 0, 1, 2, 3, 4+
};
SwapStats g_stats;
int g_refresh = 60;

int64_t clock_ns(clockid_t clock) {
    timespec ts{};
    clock_gettime(clock, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
}

double ms(int64_t ns, unsigned count) {
    return count == 0 ? 0.0 : static_cast<double>(ns) / 1e6 / static_cast<double>(count);
}

// DRM_IOCTL_WAIT_VBLANK on the active CRTC: `type` _DRM_VBLANK_RELATIVE (0 = the count now, no wait)
// or _DRM_VBLANK_ABSOLUTE (until that count; at once if it has passed). No event is asked for, so SDL's
// page-flip events on the same descriptor are untouched.
// `stamp_ns` (optional): the time of that vblank, as the kernel stamped it.
bool wait_vblank(uint32_t type, uint32_t sequence, uint32_t* reached, int64_t* stamp_ns = nullptr) {
    Pacing& p = g_pacing;
    if (p.drm_fd < 0) return false;
    drm_wait_vblank vbl;
    std::memset(&vbl, 0, sizeof vbl);
    vbl.request.type = static_cast<drm_vblank_seq_type>(type | p.pipe_bits);
    vbl.request.sequence = sequence;
    int result;
    do {
        result = ioctl(p.drm_fd, DRM_IOCTL_WAIT_VBLANK, &vbl);
    } while (result != 0 && (errno == EINTR || errno == EAGAIN));
    if (result != 0) return false;
    if (reached != nullptr) *reached = vbl.reply.sequence;
    if (stamp_ns != nullptr) {
        *stamp_ns = static_cast<int64_t>(vbl.reply.tval_sec) * 1000000000LL +
                    static_cast<int64_t>(vbl.reply.tval_usec) * 1000LL;
    }
    return true;
}

// The index of the CRTC that has a mode set (the panel's): the vblank's pipe.
int active_pipe(int fd) {
    drm_mode_card_res res;
    std::memset(&res, 0, sizeof res);
    if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) != 0 || res.count_crtcs == 0) return -1;
    std::vector<uint32_t> ids(res.count_crtcs);
    std::memset(&res, 0, sizeof res);
    res.count_crtcs = static_cast<uint32_t>(ids.size());
    res.crtc_id_ptr = static_cast<uint64_t>(reinterpret_cast<uintptr_t>(ids.data()));
    if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) != 0) return -1;
    const size_t n = std::min<size_t>(ids.size(), res.count_crtcs);
    for (size_t i = 0; i < n; ++i) {
        drm_mode_crtc crtc;
        std::memset(&crtc, 0, sizeof crtc);
        crtc.crtc_id = ids[i];
        if (ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &crtc) == 0 && crtc.mode_valid) return static_cast<int>(i);
    }
    return -1;
}

// After the first swap (SDL sets the CRTC's mode there): SDL's DRM descriptor (or our own on the same
// card), the active CRTC's pipe (TL_VBLANK_PIPE=<n> to force one), and a first count.
void open_vblank() {
    Pacing& p = g_pacing;
    p.vblank_tried = true;
    int dev_index = 0;
    SDL_SysWMinfo info;
    SDL_VERSION(&info.version);
    if (SDL_GetWindowWMInfo(g_window, &info) == SDL_TRUE && info.subsystem == SDL_SYSWM_KMSDRM) {
        dev_index = info.info.kmsdrm.dev_index;
        p.drm_fd = info.info.kmsdrm.drm_fd;
    }
    if (p.drm_fd < 0) {
        const std::string card = "/dev/dri/card" + std::to_string(dev_index < 0 ? 0 : dev_index);
        p.drm_fd = open(card.c_str(), O_RDWR | O_CLOEXEC);
        p.own_fd = p.drm_fd >= 0;
    }
    if (p.drm_fd < 0) {
        std::fprintf(stderr, "arkos: vblank: no DRM device (%s)\n", std::strerror(errno));
    } else {
        const char* forced = std::getenv("TL_VBLANK_PIPE");
        p.pipe = forced != nullptr ? std::atoi(forced) : active_pipe(p.drm_fd);
        if (p.pipe < 0) p.pipe = 0;
        p.pipe_bits = p.pipe == 0 ? 0u
                                  : ((static_cast<uint32_t>(p.pipe) << _DRM_VBLANK_HIGH_CRTC_SHIFT) &
                                     _DRM_VBLANK_HIGH_CRTC_MASK);
        uint32_t seq = 0;
        if (wait_vblank(_DRM_VBLANK_RELATIVE, 0, &seq)) {
            std::fprintf(stderr, "arkos: vblank: %s descriptor %d, pipe %d%s, count %u\n",
                         p.own_fd ? "own" : "SDL's", p.drm_fd, p.pipe, forced != nullptr ? " (TL_VBLANK_PIPE)" : "",
                         seq);
        } else {
            std::fprintf(stderr, "arkos: vblank: DRM_IOCTL_WAIT_VBLANK on pipe %d: %s\n", p.pipe,
                         std::strerror(errno));
            if (p.own_fd) close(p.drm_fd);
            p.drm_fd = -1;
        }
    }
    if (p.drm_fd < 0 && p.mode == LockMode::Manual) {
        std::fprintf(stderr, "arkos: frame_lock=%d: no vblank to wait for: off (the game paces itself)\n", p.lock);
        p.mode = LockMode::Off;
    }
}

const char* lock_name() {
    static char text[64];
    const Pacing& p = g_pacing;
    switch (p.mode) {
        case LockMode::Off: return "off";
        case LockMode::Vsync: std::snprintf(text, sizeof text, "%d (every vblank)", p.lock); break;
        case LockMode::Driver: std::snprintf(text, sizeof text, "%d (swap interval %d)", p.lock, p.interval); break;
        case LockMode::Manual:
            std::snprintf(text, sizeof text, "%d (vblank wait, every %d, pipe %d)", p.lock, p.interval, p.pipe);
            break;
    }
    return text;
}

void report_window() {
    Pacing& p = g_pacing;
    const SwapStats& s = g_stats;
    char line[512];
    int n = std::snprintf(line, sizeof line, "swap: wall %.2f ms, cpu %.2f ms, over %u frames; frame %.2f ms (max %.1f)",
                          ms(s.swap_wall, s.frames), ms(s.swap_cpu, s.frames), s.frames,
                          ms(s.frame_sum, s.frame_count), static_cast<double>(s.frame_max) / 1e6);
    auto add = [&](const char* format, auto... args) {
        if (n > 0 && static_cast<size_t>(n) < sizeof line)
            n += std::snprintf(line + n, sizeof line - static_cast<size_t>(n), format, args...);
    };
    if (p.finish) add("; glFinish wall %.2f ms, cpu %.2f ms", ms(s.finish_wall, s.frames), ms(s.finish_cpu, s.frames));
    if (p.mode == LockMode::Manual) add("; vblank wait %.2f ms", ms(s.wait_wall, s.frames));
    if (s.vblank_frames > 0)
        add("; vblanks/frame %.2f [0:%u 1:%u 2:%u 3:%u 4+:%u]",
            static_cast<double>(s.vblank_sum) / static_cast<double>(s.vblank_frames), s.vblank_hist[0],
            s.vblank_hist[1], s.vblank_hist[2], s.vblank_hist[3], s.vblank_hist[4]);
    add("; lock %s", lock_name());
    std::fprintf(stderr, "%s\n", line);

    // Swap interval 2 accepted but not kept (more than 2% of the presents came sooner): wait here instead.
    if (p.mode == LockMode::Driver && s.vblank_frames >= 30) {
        unsigned early = 0;
        for (int i = 0; i < p.interval && i < 5; ++i) early += s.vblank_hist[i];
        if (early * 50 > s.vblank_frames) {
            std::fprintf(stderr, "arkos: frame_lock=%d: swap interval %d not kept (%u of %u presents early): "
                         "waiting for the vblank instead\n", p.lock, p.interval, early, s.vblank_frames);
            SDL_GL_SetSwapInterval(1);
            p.mode = LockMode::Manual;
        }
    }
}

// bring_up: the swap interval, from TL_VSYNC and frame_lock.
void set_up_pacing() {
    Pacing& p = g_pacing;
    p.finish = std::getenv("TL_SWAP_FINISH") != nullptr && std::getenv("TL_SWAP_FINISH")[0] == '1';
    // config/test: TL_VSYNC=0 presents without waiting for the screen (for timing tests; no lock then).
    if (std::getenv("TL_VSYNC") && std::getenv("TL_VSYNC")[0] == '0') {
        SDL_GL_SetSwapInterval(0);
        if (tl::perf::frame_lock() != 0) std::fprintf(stderr, "arkos: TL_VSYNC=0: frame_lock ignored\n");
        return;
    }
    p.lock = tl::perf::frame_lock();
    if (p.lock <= 0) {
        SDL_GL_SetSwapInterval(1);
        return;
    }
    p.interval = std::clamp((g_refresh + p.lock / 2) / p.lock, 1, 4);
    if (p.interval == 1) {
        SDL_GL_SetSwapInterval(1);
        p.mode = LockMode::Vsync;
    } else if (SDL_GL_SetSwapInterval(p.interval) == 0 && SDL_GL_GetSwapInterval() == p.interval) {
        p.mode = LockMode::Driver;  // checked against the vblank count in report_window
    } else {
        std::fprintf(stderr, "arkos: swap interval %d: %s\n", p.interval, SDL_GetError());
        SDL_GL_SetSwapInterval(1);
        p.mode = LockMode::Manual;
    }
    std::fprintf(stderr, "arkos: frame_lock=%d at %d Hz: %s\n", p.lock, g_refresh, lock_name());
}

// The deferred present (frame_composer.cpp, `pipeline` in config.txt): the finished frame's swap is held
// until the next frame has issued its input, update and render-texture passes, so the GPU draws frame N
// while the CPU works on frame N+1 instead of the swap blocking on it. Only with the composer, whose
// window update calls tl_arkos_flush_present() before anything touches the window's framebuffer.
bool g_defer = false;
bool g_pending = false;

void flush_present();

// The level start held behind the loading screen (renderer_diagnostics.cpp, wqc): a level's first frames
// make what the warm-up could not (GPU skinning handed over, effect variants), 100-500 ms each. They are
// drawn but not shown, so the loading screen stays up, until 6 frames in a row come in under 45 ms
// (at least 10 frames) or 3 s pass.
int g_hold_state = 0;  // 0 off, 1 armed (deadline from the first frame), 2 holding
int64_t g_hold_start = 0, g_hold_last = 0;
int g_hold_frames = 0, g_hold_fast = 0;

bool hold_this_frame() {
    if (g_hold_state == 0) return false;
    const int64_t now = clock_ns(CLOCK_MONOTONIC);
    if (g_hold_state == 1) {
        g_hold_state = 2;
        g_hold_start = now;
        g_hold_last = 0;
        g_hold_frames = 0;
        g_hold_fast = 0;
    }
    const int64_t frame = g_hold_last != 0 ? now - g_hold_last : 0;
    g_hold_last = now;
    ++g_hold_frames;
    g_hold_fast = (frame > 0 && frame < 45000000) ? g_hold_fast + 1 : 0;
    if (now - g_hold_start < 3000000000LL && !(g_hold_frames >= 10 && g_hold_fast >= 6)) return true;
    std::fprintf(stderr, "arkos: level start held %d frames, %.0f ms\n", g_hold_frames,
                 static_cast<double>(now - g_hold_start) * 1e-6);
    g_hold_state = 0;
    return false;
}

void present() {
    if (g_window == nullptr) return;
    flush_present();  // a frame still held (no composer update came between): out first
    if (hold_this_frame()) {
        glFlush();  // drawn, not shown: the loading screen stays on the screen
        return;
    }
    tl_arkos_profile_poll();
    arkos::overlay_draw(g_width, g_height);  // the volume bar and the name keyboard over the frame
    Pacing& p = g_pacing;
    SwapStats& s = g_stats;
    if (p.finish) {
        const int64_t wall = clock_ns(CLOCK_MONOTONIC), cpu = clock_ns(CLOCK_THREAD_CPUTIME_ID);
        glFinish();
        s.finish_wall += clock_ns(CLOCK_MONOTONIC) - wall;
        s.finish_cpu += clock_ns(CLOCK_THREAD_CPUTIME_ID) - cpu;
    }
    g_pending = true;
    if (g_defer) {
        glFlush();  // the GPU starts on it now; the swap comes with the next frame
        return;
    }
    flush_present();
}

void flush_present() {
    if (!g_pending || g_window == nullptr) return;
    g_pending = false;
    Pacing& p = g_pacing;
    SwapStats& s = g_stats;
    if (p.mode == LockMode::Manual && p.have_seq) {
        // The last flip lands on the vblank after last_seq; this one may be queued once `interval - 1`
        // more have passed (at once if they have: a late frame is not held back further).
        glFlush();  // the GPU starts on the frame while this thread waits
        const int64_t wall = clock_ns(CLOCK_MONOTONIC);
        wait_vblank(_DRM_VBLANK_ABSOLUTE, p.last_seq + static_cast<uint32_t>(p.interval), nullptr);
        s.wait_wall += clock_ns(CLOCK_MONOTONIC) - wall;
    }
    const int64_t wall0 = clock_ns(CLOCK_MONOTONIC), cpu0 = clock_ns(CLOCK_THREAD_CPUTIME_ID);
    SDL_GL_SwapWindow(g_window);
    const int64_t wall1 = clock_ns(CLOCK_MONOTONIC), cpu1 = clock_ns(CLOCK_THREAD_CPUTIME_ID);
    s.swap_wall += wall1 - wall0;
    s.swap_cpu += cpu1 - cpu0;

    if (!p.vblank_tried) open_vblank();
    uint32_t seq = 0;
    int64_t seq_ns = 0;
    if (p.drm_fd >= 0 && wait_vblank(_DRM_VBLANK_RELATIVE, 0, &seq, &seq_ns)) {
        p.last_seq_ns = seq_ns;
        if (p.have_seq) {
            const uint32_t d = seq - p.last_seq;
            s.vblank_sum += d;
            ++s.vblank_frames;
            ++s.vblank_hist[std::min<uint32_t>(d, 4)];
        }
        p.last_seq = seq;
        p.have_seq = true;
    } else {
        p.have_seq = false;
    }

    if (p.last_swap_end != 0) {
        const int64_t frame = wall1 - p.last_swap_end;
        s.frame_sum += frame;
        s.frame_max = std::max(s.frame_max, frame);
        ++s.frame_count;
    }
    p.last_swap_end = wall1;
    ++s.frames;
    if (s.start == 0) {
        s.start = wall1;
    } else if (wall1 - s.start >= 5000000000LL) {
        report_window();
        s = SwapStats{};
        s.start = wall1;
    }
}

void make_current() {
    if (g_window == nullptr || g_context == nullptr) return;
    // SDL still takes its context for current (OGRE's old Root let go of it with eglMakeCurrent behind
    // SDL's back) and would skip the call: release it through SDL first, then make it current again.
    SDL_GL_MakeCurrent(g_window, nullptr);
    if (SDL_GL_MakeCurrent(g_window, g_context) != 0)
        std::fprintf(stderr, "arkos: SDL_GL_MakeCurrent: %s\n", SDL_GetError());
}

bool bring_up() {
    static bool tried = false;
    if (tried) return g_window != nullptr;
    tried = true;

    SDL_SetHint(SDL_HINT_NO_SIGNAL_HANDLERS, "1");
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_GAMECONTROLLER | SDL_INIT_EVENTS) != 0) {
        std::fprintf(stderr, "SDL_Init: %s\n", SDL_GetError());
        return false;
    }
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 0);
    // The automap's minimap blends against alpha (see OGRE's Switch window): ask for it, and a
    // 24-bit depth with stencil.
    SDL_GL_SetAttribute(SDL_GL_RED_SIZE, 8);
    SDL_GL_SetAttribute(SDL_GL_GREEN_SIZE, 8);
    SDL_GL_SetAttribute(SDL_GL_BLUE_SIZE, 8);
    SDL_GL_SetAttribute(SDL_GL_ALPHA_SIZE, 8);
    SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE, 24);
    SDL_GL_SetAttribute(SDL_GL_STENCIL_SIZE, 8);
    SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);

    SDL_DisplayMode mode;
    if (SDL_GetDesktopDisplayMode(0, &mode) == 0 && mode.w > 0 && mode.h > 0) {
        g_width = mode.w;
        g_height = mode.h;
        if (mode.refresh_rate > 0) g_refresh = mode.refresh_rate;
    }
    // 4x MSAA: on the Mali's tiles it is resolved on the chip, close to free, and it smooths the 3D
    // scene's edges without softening the interface (the recomp's FXAA, the cheap way here).
    // config.txt `msaa=0` turns it off.
    bool msaa = true;
    {
        std::ifstream cfg("config.txt");
        std::string line;
        while (std::getline(cfg, line))
            if (line.rfind("msaa=", 0) == 0) msaa = line.substr(5) != "0";
    }
    if (msaa) {
        SDL_GL_SetAttribute(SDL_GL_MULTISAMPLEBUFFERS, 1);
        SDL_GL_SetAttribute(SDL_GL_MULTISAMPLESAMPLES, 4);
    }
    g_window = SDL_CreateWindow("Torchlight", SDL_WINDOWPOS_UNDEFINED, SDL_WINDOWPOS_UNDEFINED,
                                g_width, g_height, SDL_WINDOW_OPENGL | SDL_WINDOW_FULLSCREEN);
    if (g_window == nullptr && msaa) {
        // The driver has no multisampled config: without.
        SDL_GL_SetAttribute(SDL_GL_MULTISAMPLEBUFFERS, 0);
        SDL_GL_SetAttribute(SDL_GL_MULTISAMPLESAMPLES, 0);
        g_window = SDL_CreateWindow("Torchlight", SDL_WINDOWPOS_UNDEFINED, SDL_WINDOWPOS_UNDEFINED,
                                    g_width, g_height, SDL_WINDOW_OPENGL | SDL_WINDOW_FULLSCREEN);
    }
    if (g_window == nullptr) {
        std::fprintf(stderr, "SDL_CreateWindow: %s\n", SDL_GetError());
        return false;
    }
    g_context = SDL_GL_CreateContext(g_window);
    if (g_context == nullptr) {
        // No GLES 3 (an older driver): GLES 2 is what OGRE's render system needs.
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 2);
        g_context = SDL_GL_CreateContext(g_window);
    }
    int samples = 0;
    SDL_GL_GetAttribute(SDL_GL_MULTISAMPLESAMPLES, &samples);
    std::fprintf(stderr, "arkos: %d samples per pixel\n", samples);
    if (g_context == nullptr) {
        std::fprintf(stderr, "SDL_GL_CreateContext: %s\n", SDL_GetError());
        SDL_DestroyWindow(g_window);
        g_window = nullptr;
        return false;
    }
    SDL_GL_MakeCurrent(g_window, g_context);
    set_up_pacing();  // the swap interval: TL_VSYNC=0 none, else 1, or config.txt's frame_lock
    SDL_GL_GetDrawableSize(g_window, &g_width, &g_height);
    SDL_ShowCursor(SDL_DISABLE);
    ogre_arkos_present = present;
    arkos::volume_start();
    tl_arkos_profile_start();
    ogre_arkos_make_current = make_current;
    std::fprintf(stderr, "arkos: screen %dx%d\n", g_width, g_height);
    return true;
}

}  // namespace

// platform_input.cpp: Select + Start held.
extern "C" void tl_arkos_flush_present() { flush_present(); }

// renderer_diagnostics.cpp (wqc), as a level is placed: hold its first frames (see hold_this_frame()).
extern "C" void tl_arkos_hold_level_start() {
    if (std::getenv("TL_HOLD_OFF") != nullptr) return;
    g_hold_state = 1;
}

// renderer_world.cpp's main loop (scripts/mods/wqe_paced_delta.py): the frame's time for the game.
// Under the frame lock every frame is shown on a vblank, `interval` vblanks after the one before, but
// the loop reads its clock before the deferred present's vblank wait (mid-frame), so the measured time
// swings with whatever the frame did before that wait (25-41 ms around 33.3 at frame_lock=30). Moved
// by that time, every unit's step on screen swings with it while the frames come evenly: a walking pet
// shakes. Here, under the lock: the time between the vblanks of the last two presents (kernel stamps),
// which is how far apart the last two frames were shown (2 vblanks = 33.3 ms in steady play, 3 after a
// late frame). The measured time where there is no such pair: no lock, no vblank counter, no present
// since the last call (frames held behind the loading screen) or a gap over 12 vblanks (a load).
// TL_PACED_DELTA_OFF=1: the measured time always (A/B).
extern "C" float tl_arkos_paced_delta(float measured) {
    static const bool off = [] {
        const char* v = std::getenv("TL_PACED_DELTA_OFF");
        return v != nullptr && *v != '\0' && std::strcmp(v, "0") != 0;
    }();
    Pacing& p = g_pacing;
    if (off || p.mode == LockMode::Off || !p.have_seq) {
        p.paced_have = false;
        return measured;
    }
    if (!p.paced_have) {
        p.paced_have = true;
        p.paced_seq = p.last_seq;
        p.paced_ns = p.last_seq_ns;
        return measured;
    }
    const uint32_t vblanks = p.last_seq - p.paced_seq;
    const int64_t span = p.last_seq_ns - p.paced_ns;
    p.paced_seq = p.last_seq;
    p.paced_ns = p.last_seq_ns;
    if (vblanks == 0 || vblanks > 12 || span <= 0) return measured;
    return static_cast<float>(static_cast<double>(span) * 1e-9);
}

extern "C" void tl_arkos_defer_present(int on) {
    if (!on) flush_present();
    g_defer = on != 0;
    std::fprintf(stderr, "arkos: deferred present %s\n", g_defer ? "on" : "off");
}

extern "C" void tl_arkos_request_quit() {
    if (g_quit) return;
    g_quit = true;
    std::fprintf(stderr, "arkos: Select + Start: quitting\n");
    // The game leaves its loops (saving on the way, as on quitting), but a device build goes back to its
    // title menu rather than ending: give it 5 s, then end the program.
    std::thread([] {
        std::this_thread::sleep_for(std::chrono::seconds(5));
        std::fprintf(stderr, "arkos: still running 5 s after Select + Start: exit\n");
        std::_Exit(0);
    }).detach();
}

// main.cpp's device defaults: the size the game is laid out for is the screen's.
extern "C" void tl_arkos_screen_size(unsigned* width, unsigned* height) {
    bring_up();
    *width = static_cast<unsigned>(g_width);
    *height = static_cast<unsigned>(g_height);
}

namespace tl::core {

// The port's folder: the launcher starts the program there, beside pak.zip and music/.
const std::string& platform_data_root() {
    static const std::string root = "./";
    return root;
}

std::string platform_program_folder() {
    char buffer[4096] = {};
    const ssize_t length = readlink("/proc/self/exe", buffer, sizeof buffer - 1);
    if (length <= 0) return {};
    std::string path(buffer, static_cast<size_t>(length));
    const size_t slash = path.find_last_of('/');
    return slash == std::string::npos ? std::string() : path.substr(0, slash + 1);
}

void platform_window_params(std::map<std::string, std::string>& params) {
    (void)params;
    bring_up();
    make_current();
}

void platform_error_message(const std::string& summary, const std::string& detail) {
    TL_LOG_ERROR("%s", summary.c_str());
    std::fprintf(stderr, "%s\n\n%s\n", summary.c_str(), detail.c_str());
}

void pump_events() {
    note_events_pumped();
    // The pad is polled (platform_input.cpp); here only what ends the program.
    SDL_PumpEvents();
    SDL_Event events[16];
    int n;
    while ((n = SDL_PeepEvents(events, 16, SDL_GETEVENT, SDL_QUIT, SDL_QUIT)) > 0) g_quit = true;
    (void)n;
    SDL_FlushEvents(SDL_FIRSTEVENT, SDL_LASTEVENT);
}

bool should_keep_running() { return !g_quit; }

// The panel runs at 60; vsync holds it.
void platform_set_frame_rate(float fps) {
    if (g_pacing.mode != LockMode::Off && fps > 0.0f)
        std::fprintf(stderr, "arkos: frame_lock=%d: the vblank paces the frame, fps_limit=%g's sleep skipped\n",
                     g_pacing.lock, static_cast<double>(fps));
}

// The game's fps_limit pacing (Renderer::Impl::pace_frame, its only caller). Under a frame lock the vblank
// paces the frame: a sleep on the steady clock beside it would drift against the panel and now and then
// push a present past its vblank.
void platform_sleep_until(std::chrono::steady_clock::time_point deadline) {
    if (g_pacing.mode != LockMode::Off) return;
    std::this_thread::sleep_until(deadline);
}

// 2 GB shared with the GPU: what the process holds against the system's total.
bool memory_usage(unsigned long long& used, unsigned long long& total) {
    std::ifstream status("/proc/self/status");
    std::string key;
    unsigned long long rss_kb = 0;
    while (status >> key) {
        if (key == "VmRSS:") {
            status >> rss_kb;
            break;
        }
        status.ignore(4096, '\n');
    }
    std::ifstream meminfo("/proc/meminfo");
    unsigned long long total_kb = 0;
    while (meminfo >> key) {
        if (key == "MemTotal:") {
            meminfo >> total_kb;
            break;
        }
        meminfo.ignore(4096, '\n');
    }
    if (rss_kb == 0 || total_kb == 0) return false;
    used = rss_kb * 1024ULL;
    total = total_kb * 1024ULL;
    return true;
}

// ArkOS's governor is the user's (the launcher sets performance for the game).
void set_loading_boost(bool on) { (void)on; }

bool core_busy(float busy[kCoreCount]) {
    (void)busy;
    return false;
}

bool clock_rates(unsigned& cpu_mhz, unsigned& gpu_mhz, unsigned& memory_mhz) {
    (void)cpu_mhz;
    (void)gpu_mhz;
    (void)memory_mhz;
    return false;
}

void prepare_worker_thread(unsigned index) { (void)index; }

void start_gpu_waits() {}
bool gpu_wait_times(GpuWaitTimes& game, GpuWaitTimes& others) {
    (void)game;
    (void)others;
    return false;
}
const char* gpu_wait_name(int kind) {
    (void)kind;
    return "";
}

}  // namespace tl::core
