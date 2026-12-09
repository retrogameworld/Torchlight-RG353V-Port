// Torchlight (RG353V, wpa round 5, replacing wpd round 4): the frame-budget governor of the
// adaptive render trades. Main thread only, header-only, no render includes. Same read API as
// round 4: tl::core::wpd_r4_governor(), tl::core::wpd_r4_level() (0..3; 0 = rendering exactly as
// without any trade).
//
// WHY ROUND 5: round 4 engaged on the main thread's CPU time per frame (busy). At frame_lock 30
// busy sits at 30-33 ms in the town and in most fights with only 0-2 % late frames, so it went to
// level 3 in the town and stayed there. Busy is now measured for the log only; it engages nothing.
//
// INPUTS, once per frame at its start (FrameClock::frameStarted, via Renderer::Impl::wpd_govern):
//  - late: the wall time since the last frame's start above 1.25 frame-lock periods (> 41.7 ms
//    at frame_lock 30): a present that missed its vblank pair. A frame longer than 250 ms (a
//    load, a hitch) is no sample at all.
//  - playing: a level is up and no menu, cinematic or loading screen (wpd_govern computes it).
//  - combat: bits the caller supplies (kCombatUnits: >= TL_GOV_UNITS live hostile targetable
//    units near the hero; kCombatMissiles: >= 8 missiles in flight). The caller evaluates them
//    LAZILY: only when combat_due() says so (every 10th frame, and only while the late window
//    holds >= 2 late frames or the level is > 0), so a calm scene pays nothing; between two
//    evaluations the last answer holds. The town has no hostile units: it can never engage.
//
// LEVELS AND HYSTERESIS (frames are sampled frames; the late window is a ring of the last 30/60
// sampled frames, emptied at every level change and when play starts):
//  - The first TL_GOV_WARMUP (60) frames after play starts are ignored (load, shader compiles).
//  - Up 0->1: >= TL_GOV_LATE (4, i.e. ~27-28 fps) late frames in the last 30 and >=
//    TL_GOV_LATE60 (7, ~28.4 fps over 2 s) in the last 60: sustained, not a chance cluster (2 %
//    random late frames, a calm fight, reach 4 of 30 about once a minute, 7 of 60 rarely)
//    AND combat, and at least TL_GOV_HOLD (45) frames since the last change (no hold on the first
//    engagement).
//  - Up 1->2->3: the same test again, one level at a time, each after TL_GOV_HOLD frames at the
//    current level (the window was emptied at the change, so only frames at this level count).
//  - Release (a), the fight is over: combat false for TL_GOV_CALM (90 = 3 s) frames, then one
//    level down every 20 frames to 0; the probe backoff (below) is forgotten.
//  - Release (b), still fighting but on time: combat true and <= TL_GOV_QUIET (2) late frames in
//    the last 60 (the window holds only frames since the last change) for
//    `release` frames in a row (TL_GOV_RELEASE, 150 = 5 s): ONE level down as a probe. If the
//    governor has to step back up within 150 frames of a probe, `release` doubles (cap 900 =
//    30 s) until combat goes false, so a borderline fight cannot flip the trades on and off with a
//    few-second period: the probes come 5, 10, 20, 30 s apart.
//  - Not playing, frame_lock 0 or headless: level 0 at once, history dropped.
//  - TL_GOV=0..3 (alias TL_WPD_GOV) forces the level while playing. TL_WPA_OFF=1/all/r5/r5gov
//    or TL_WPD_OFF=1/all pins the level to 0 (every trade off: today's frame).
//  - TL_GOV_LOG=1: the caller logs every level change with its reason (transition()).
//
// The core is a pure function of its inputs (step_inputs()); step() only reads the clocks, so a
// host-side test can replay synthetic traces.
#pragma once

#if defined(TL_PLATFORM_ARKOS)

#include <cstdint>
#include <cstdlib>
#include <ctime>

#include "core/wpa_r5_switch.h"

namespace tl::core {

class WpdGovernor {
public:
    static constexpr int kLevels = 4;
    /// Combat bits (the caller's evaluation).
    static constexpr unsigned kCombatUnits = 1u;
    static constexpr unsigned kCombatMissiles = 2u;

    enum class Reason { None, Engage, StepUp, Calm, Probe, NotPlaying, Forced };

    /// The last level change and why.
    struct Transition {
        int from = 0;
        int to = 0;
        Reason reason = Reason::None;
        int late30 = 0;
        int late60 = 0;
        unsigned combat = 0;
        unsigned release = 0;  ///< the probe release time after this change (frames)
    };

    /// Every ~5 s for the log.
    struct Window {
        unsigned frames_at[kLevels] = {};
        unsigned changes = 0;
        unsigned late = 0;
        double busy_sum_ms = 0.0;
        unsigned samples = 0;
        int max_late30 = 0;
        unsigned combat_seen = 0;  ///< every combat bit seen in the window
        unsigned max_units = 0;
        unsigned max_missiles = 0;
        unsigned max_particles = 0;
    };

    WpdGovernor() {
        late_need_ = static_cast<int>(env_int("TL_GOV_LATE", 4, 1, 30));
        late60_need_ = static_cast<int>(env_int("TL_GOV_LATE60", 7, 0, 60));
        quiet_max_ = static_cast<int>(env_int("TL_GOV_QUIET", 2, 0, 60));
        hold_ = env_int("TL_GOV_HOLD", 45, 1, 100000);
        calm_need_ = env_int("TL_GOV_CALM", 90, 1, 100000);
        release_base_ = env_int("TL_GOV_RELEASE", 150, 1, 100000);
        warmup_ = env_int("TL_GOV_WARMUP", 60, 0, 100000);
        log_ = env_int("TL_GOV_LOG", 0, 0, 1) != 0;
        forced_ = env_level("TL_GOV");
        if (forced_ < 0) forced_ = env_level("TL_WPD_GOV");
        pinned_ = !wpa_r5_on("r5gov") || wpd_all_off();
        release_ = release_base_;
    }

    /// The level the trades read this frame.
    int level() const { return level_; }
    int forced() const { return pinned_ ? -1 : forced_; }
    bool pinned() const { return pinned_; }
    bool log_transitions() const { return log_; }
    const Transition& transition() const { return transition_; }
    /// The combat bits held since the last evaluation (0 while none is due).
    unsigned combat() const { return combat_; }

    /// Whether the caller should evaluate the combat signal this frame (then set_combat()).
    /// Only while the late window holds >= 2 late frames or a trade is engaged, every 10th frame.
    bool combat_due() {
        if (level_ == 0 && late30() < 2) {
            combat_tick_ = 0;  // the first frame it is wanted evaluates at once
            combat_ = 0;
            return false;
        }
        if (combat_tick_ == 0) {
            combat_tick_ = 9;
            return true;
        }
        --combat_tick_;
        return false;
    }

    void set_combat(unsigned bits, unsigned units, unsigned missiles, unsigned particles) {
        combat_ = bits;
        window_.combat_seen |= bits;
        if (units > window_.max_units) window_.max_units = units;
        if (missiles > window_.max_missiles) window_.max_missiles = missiles;
        if (particles > window_.max_particles) window_.max_particles = particles;
    }

    /// Once per frame, at its start: the clocks, then step_inputs() with the held combat bits.
    /// `lock_fps` = frame_lock (0 = none). Returns true when the level changed.
    bool step(int lock_fps, bool playing) {
        const int64_t wall = clock_ns(CLOCK_MONOTONIC);
        const int64_t cpu = clock_ns(CLOCK_THREAD_CPUTIME_ID);
        const double wall_ms = last_wall_ != 0 ? static_cast<double>(wall - last_wall_) / 1e6 : 0.0;
        const double busy_ms = static_cast<double>(cpu - last_cpu_) / 1e6;
        last_wall_ = wall;
        last_cpu_ = cpu;
        return step_inputs(wall_ms, busy_ms, playing, lock_fps, combat_);
    }

    /// The pure core. `wall_ms` <= 0 = no previous frame. Returns true when the level changed.
    bool step_inputs(double wall_ms, double busy_ms, bool playing, int lock_fps, unsigned combat) {
        combat_ = combat;
        clock_ms_ += wall_ms > 0.0 ? wall_ms : 0.0;
        const int before = level_;
        const bool sample = wall_ms > 0.0 && wall_ms < 250.0;
        if (!playing || lock_fps <= 0) {
            drop_history();
            set_level(0, Reason::NotPlaying);
        } else if (pinned_) {
            set_level(0, Reason::Forced);
        } else if (forced_ >= 0) {
            set_level(forced_, Reason::Forced);
        } else if (sample) {
            const double period = 1000.0 / static_cast<double>(lock_fps);
            const bool late = wall_ms > period * 1.25;
            ++window_.samples;
            window_.busy_sum_ms += busy_ms;
            if (late) ++window_.late;
            if (played_ < warmup_) {
                ++played_;
            } else {
                decide(late, combat);
            }
        }
        if (level_ != before) ++window_.changes;
        ++window_.frames_at[level_];
        return level_ != before;
    }

    /// Every ~5 s: the window's numbers (true), then a new window.
    bool take_window(Window& out) {
        if (clock_ms_ - window_start_ms_ < 5000.0) return false;
        out = window_;
        window_ = Window{};
        window_start_ms_ = clock_ms_;
        return true;
    }

    int late30() const { return popcount(hist_ & kMask30); }
    int late60() const { return popcount(hist_ & kMask60); }
    unsigned release_frames() const { return release_; }

    static const char* reason_name(Reason r) {
        switch (r) {
            case Reason::Engage: return "engage";
            case Reason::StepUp: return "step up";
            case Reason::Calm: return "fight over";
            case Reason::Probe: return "probe";
            case Reason::NotPlaying: return "not playing";
            case Reason::Forced: return "forced";
            case Reason::None: break;
        }
        return "-";
    }

private:
    static constexpr uint64_t kMask30 = (1ull << 30) - 1ull;
    static constexpr uint64_t kMask60 = (1ull << 60) - 1ull;
    static constexpr unsigned kCalmStep = 20;    // frames between two calm steps down
    static constexpr unsigned kProbeWatch = 150;  // a step up this soon after a probe backs off
    static constexpr unsigned kReleaseCap = 900;

    void decide(bool late, unsigned combat) {
        hist_ = (hist_ << 1) | (late ? 1ull : 0ull);
        const int l30 = late30();
        if (l30 > window_.max_late30) window_.max_late30 = l30;
        if (since_change_ < 0xffffffu) ++since_change_;
        if (since_probe_ < 0xffffffu) ++since_probe_;
        const bool fighting = combat != 0;
        calm_ = fighting ? 0 : calm_ + 1;
        quiet_ = fighting && late60() <= quiet_max_ ? quiet_ + 1 : 0;
        if (calm_ >= calm_need_) release_ = release_base_;  // the fight is over: no backoff
        const bool over = l30 >= late_need_ && late60() >= late60_need_;
        if (fighting && over && level_ < kLevels - 1 && since_change_ >= hold_) {
            if (since_probe_ < kProbeWatch) {
                release_ = release_ * 2 < kReleaseCap ? release_ * 2 : kReleaseCap;
            }
            since_probe_ = 0xffffffu;
            change(level_ + 1, level_ == 0 ? Reason::Engage : Reason::StepUp, combat);
        } else if (level_ > 0 && calm_ >= calm_need_ && since_change_ >= kCalmStep) {
            change(level_ - 1, Reason::Calm, combat);
        } else if (level_ > 0 && quiet_ >= release_) {
            since_probe_ = 0;
            change(level_ - 1, Reason::Probe, combat);
        }
    }

    void change(int to, Reason why, unsigned combat) {
        transition_ = Transition{level_, to, why, late30(), late60(), combat, release_};
        level_ = to;
        hist_ = 0;
        since_change_ = 0;
        quiet_ = 0;
    }

    void set_level(int to, Reason why) {
        if (to == level_) return;
        transition_ = Transition{level_, to, why, late30(), late60(), combat_, release_};
        level_ = to;
    }

    void drop_history() {
        hist_ = 0;
        played_ = 0;
        calm_ = 0;
        quiet_ = 0;
        since_change_ = 0xffffffu;  // a new fight may engage at once
        since_probe_ = 0xffffffu;
        release_ = release_base_;
        combat_ = 0;
        combat_tick_ = 0;
    }

    static int popcount(uint64_t bits) {
        int n = 0;
        for (; bits != 0; bits &= bits - 1) ++n;
        return n;
    }
    static int64_t clock_ns(clockid_t clock) {
        timespec ts{};
        clock_gettime(clock, &ts);
        return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
    }
    static unsigned env_int(const char* name, long fallback, long lo, long hi) {
        const char* v = std::getenv(name);
        long n = fallback;
        if (v != nullptr && *v != '\0') {
            char* end = nullptr;
            const long f = std::strtol(v, &end, 10);
            if (end != v && f >= lo && f <= hi) n = f;
        }
        return static_cast<unsigned>(n);
    }
    static int env_level(const char* name) {
        const char* v = std::getenv(name);
        if (v != nullptr && *v >= '0' && *v <= '3' && v[1] == '\0') return *v - '0';
        return -1;
    }

    int late_need_ = 4;
    int late60_need_ = 7;
    int quiet_max_ = 2;
    unsigned hold_ = 45;
    unsigned calm_need_ = 90;
    unsigned release_base_ = 150;
    unsigned warmup_ = 60;
    bool log_ = false;
    int forced_ = -1;
    bool pinned_ = false;

    int level_ = 0;
    uint64_t hist_ = 0;
    unsigned played_ = 0;
    unsigned since_change_ = 0xffffffu;
    unsigned since_probe_ = 0xffffffu;
    unsigned calm_ = 0;
    unsigned quiet_ = 0;
    unsigned release_ = 150;
    unsigned combat_ = 0;
    unsigned combat_tick_ = 0;
    Transition transition_;

    int64_t last_wall_ = 0;
    int64_t last_cpu_ = 0;
    double clock_ms_ = 0.0;
    double window_start_ms_ = 0.0;
    Window window_;
};

/// The one governor (main thread).
inline WpdGovernor& wpd_r4_governor() {
    static WpdGovernor governor;
    return governor;
}

/// The governor's level this frame (0 when nothing is engaged).
inline int wpd_r4_level() { return wpd_r4_governor().level(); }

}  // namespace tl::core

#endif  // TL_PLATFORM_ARKOS
