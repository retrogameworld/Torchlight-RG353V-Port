// ArkOS (RG353V): a sampling profiler for the port's speed work. With `TL_PROFILE=<file>` the process's CPU time is
// sampled every 2 ms (SIGPROF): the program counter and the link register (the caller, for a sample inside the GL
// driver or the C library). Sampling starts `TL_PROFILE_AFTER` seconds in (past the loading); after
// `TL_PROFILE_SAMPLES` samples (default 15000) they are written with /proc/self/maps, and symbolised on the PC with
// the unstripped binary (scripts/profile_report.py).
#include <SDL.h>

#include <algorithm>
#include <atomic>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include <pthread.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <time.h>
#include <ucontext.h>
#include <unistd.h>

// Long-frame mode (TL_PROFILE=<file> TL_PROFILE_LONG=<ms>): the game's thread sampled every 1 ms with its call
// stack (frame pointers: a build with -fno-omit-frame-pointer, TL_CXXFLAGS in build-tl.sh), the samples kept
// only for a frame that took at least <ms>: written as <file>.<n> (up to TL_PROFILE_FRAMES, default 40), each
// with /proc/self/maps, for scripts/profile_long.py.
namespace {
constexpr int kRing = 8192;
constexpr int kDepth = 28;
struct StackSample {
    uintptr_t pc, lr;
    uintptr_t ret[kDepth];
    int depth;
};
StackSample g_ring[kRing];
std::atomic<int> g_ring_n{0};
long g_main_tid = 0;
uintptr_t g_stack_lo = 0, g_stack_hi = 0;
int g_long_ms = 0;
int g_long_max = 40;
int g_long_written = 0;
int64_t g_frame_start = 0;

int64_t now_ns() {
    timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return static_cast<int64_t>(t.tv_sec) * 1000000000LL + t.tv_nsec;
}

void on_sample_long(int, siginfo_t*, void* context) {
    if (syscall(SYS_gettid) != g_main_tid) return;
    const int i = g_ring_n.fetch_add(1, std::memory_order_relaxed);
    if (i >= kRing) return;
    const auto* uc = static_cast<ucontext_t*>(context);
    StackSample& s = g_ring[i];
    s.pc = static_cast<uintptr_t>(uc->uc_mcontext.pc);
    s.lr = static_cast<uintptr_t>(uc->uc_mcontext.regs[30]);
    uintptr_t fp = static_cast<uintptr_t>(uc->uc_mcontext.regs[29]);
    int d = 0;
    while (d < kDepth && fp >= g_stack_lo && fp + 16 <= g_stack_hi && (fp & 7) == 0) {
        const uintptr_t* frame = reinterpret_cast<const uintptr_t*>(fp);
        const uintptr_t next = frame[0];
        s.ret[d++] = frame[1];
        if (next <= fp) break;
        fp = next;
    }
    s.depth = d;
}

void write_long_frame(double ms, int n) {
    char path[512];
    std::snprintf(path, sizeof path, "%s.%d", std::getenv("TL_PROFILE"), g_long_written);
    FILE* f = std::fopen(path, "w");
    if (f == nullptr) return;
    std::fprintf(f, "frame %.1f samples %d\n", ms, n);
    for (int i = 0; i < n; ++i) {
        const StackSample& s = g_ring[i];
        std::fprintf(f, "%lx %lx", static_cast<unsigned long>(s.pc), static_cast<unsigned long>(s.lr));
        for (int d = 0; d < s.depth; ++d) std::fprintf(f, " %lx", static_cast<unsigned long>(s.ret[d]));
        std::fputc('\n', f);
    }
    std::fprintf(f, "maps\n");
    if (FILE* m = std::fopen("/proc/self/maps", "r")) {
        char line[512];
        while (std::fgets(line, sizeof line, m)) std::fputs(line, f);
        std::fclose(m);
    }
    std::fclose(f);
    ++g_long_written;
    std::fprintf(stderr, "profile: long frame %.1f ms, %d samples, into %s\n", ms, n, path);
}
}  // namespace

namespace {

constexpr int kMax = 200000;
uintptr_t g_pc[kMax];
uintptr_t g_lr[kMax];
std::atomic<int> g_count{0};
int g_wanted = 15000;
const char* g_path = nullptr;
bool g_written = false;
bool g_started = false;
unsigned g_after_ms = 0;

void on_sample(int, siginfo_t*, void* context) {
    const int i = g_count.fetch_add(1, std::memory_order_relaxed);
    if (i >= kMax) return;
    const auto* uc = static_cast<ucontext_t*>(context);
    g_pc[i] = static_cast<uintptr_t>(uc->uc_mcontext.pc);
    g_lr[i] = static_cast<uintptr_t>(uc->uc_mcontext.regs[30]);
}

}  // namespace

extern "C" void tl_arkos_profile_start() {
    g_path = std::getenv("TL_PROFILE");
    if (g_path == nullptr) return;
    if (const char* n = std::getenv("TL_PROFILE_SAMPLES")) g_wanted = std::atoi(n);
    if (g_wanted <= 0 || g_wanted > kMax) g_wanted = 15000;
    if (const char* a = std::getenv("TL_PROFILE_AFTER")) g_after_ms = static_cast<unsigned>(std::atoi(a)) * 1000u;
    if (const char* l = std::getenv("TL_PROFILE_LONG")) g_long_ms = std::atoi(l);
    if (const char* m = std::getenv("TL_PROFILE_FRAMES")) g_long_max = std::atoi(m);
    if (g_long_ms > 0) {
        g_main_tid = syscall(SYS_gettid);
        pthread_attr_t attr;
        if (pthread_getattr_np(pthread_self(), &attr) == 0) {
            void* addr = nullptr;
            size_t size = 0;
            pthread_attr_getstack(&attr, &addr, &size);
            g_stack_lo = reinterpret_cast<uintptr_t>(addr);
            g_stack_hi = g_stack_lo + size;
            pthread_attr_destroy(&attr);
        }
    }
    struct sigaction sa;
    std::memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = g_long_ms > 0 ? on_sample_long : on_sample;
    sa.sa_flags = SA_SIGINFO | SA_RESTART;
    sigaction(SIGPROF, &sa, nullptr);
    std::fprintf(stderr, "profile: into %s, from %u ms, %d samples\n", g_path, g_after_ms, g_wanted);
}

// Once a frame (from the present).
extern "C" void tl_arkos_profile_poll() {
    if (g_path == nullptr || g_written) return;
    if (g_long_ms > 0 && g_started) {
        const int64_t now = now_ns();
        const double ms = static_cast<double>(now - g_frame_start) * 1e-6;
        const int n = std::min(g_ring_n.load(), kRing);
        if (ms >= g_long_ms && n > 0 && g_long_written < g_long_max) write_long_frame(ms, n);
        g_ring_n.store(0);
        g_frame_start = now_ns();
        return;
    }
    if (!g_started) {
        if (SDL_GetTicks() < g_after_ms) return;
        g_started = true;
        g_frame_start = now_ns();
        itimerval t{};
        t.it_interval.tv_usec = g_long_ms > 0 ? 1000 : 2000;
        t.it_value.tv_usec = g_long_ms > 0 ? 1000 : 2000;
        setitimer(ITIMER_PROF, &t, nullptr);
        std::fprintf(stderr, "profile: sampling\n");
        return;
    }
    if (g_count.load() < g_wanted) return;
    g_written = true;
    itimerval off{};
    setitimer(ITIMER_PROF, &off, nullptr);
    FILE* f = std::fopen(g_path, "w");
    if (f == nullptr) return;
    const int n = std::min(g_count.load(), kMax);
    std::fprintf(f, "samples %d\n", n);
    for (int i = 0; i < n; ++i)
        std::fprintf(f, "%lx %lx\n", static_cast<unsigned long>(g_pc[i]), static_cast<unsigned long>(g_lr[i]));
    std::fprintf(f, "maps\n");
    if (FILE* m = std::fopen("/proc/self/maps", "r")) {
        char line[512];
        while (std::fgets(line, sizeof line, m)) std::fputs(line, f);
        std::fclose(m);
    }
    std::fclose(f);
    std::fprintf(stderr, "profile: %d samples written to %s\n", n, g_path);
}
