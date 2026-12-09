"""wpc round 2: LevelScript's per-frame unit-trigger lists and monster walk without object scans
(ArkOS only). Builds on round 1's shape cache (scripts/mods/wpg_script.py).

1. 'triggers': the shape cache also keeps the indices of the `Unit Trigger` objects (and of the
   monsters). unit_triggers() / every_unit_trigger() return a UnitTriggerList: a shared,
   immutable snapshot of the views (range-for, size, [], converts to the old vector). A machine
   keeps its last two snapshots; a call walks only the trigger objects comparing them with the
   snapshot field by field (bitwise for the floats) and hands the same snapshot back when all
   match (no allocation, no string copy). On a difference the snapshot is rewritten in place
   when nobody else holds it, else a new one is made, so a loop still iterating the old one
   keeps its by-value snapshot. unit_trigger(id) reads the first matching trigger object.
2. 'chars': update_characters walks the cached monster indices; after any change of objects_
   during a character's update it takes the list again and goes on at the first monster index
   above the current one, which is the index the original `++i` scan reaches.
3. 'misc': idle_mimics()/units_with_effects() return at once with no characters; idle_mimics
   reads the character's MIMICIDLE before looking the node up.

Switch: TL_WPC_OFF is a comma list: '1' (round 1's switch: also drops the shape cache) or
'all' or 'r2' = this round off; 'triggers', 'chars', 'misc' one part off. Default on.
TL_WPC_CHECK=1 also runs the original scans and compares (mismatches logged, counted in the
'  wpc r2:' line logged every 5 s).
"""
from _modlib import ROOT, edit


def put(rel, old, new):
    """edit() for an insertion whose new text contains the old: skipped when already applied."""
    if new in (ROOT / rel).read_text(encoding="utf-8"):
        return
    edit(rel, old, new)


# ---------------------------------------------------------------------------
# script.h
# ---------------------------------------------------------------------------
H = "src/core/script.h"

H_LISTS_OLD = (
    "    /// The enabled ones.\n"
    "    std::vector<UnitTriggerView> unit_triggers() const;\n"
    "    /// Every one, enabled or not: `CTriggerUnit::update`\n"
    "    /// does not ask.\n"
    "    std::vector<UnitTriggerView> every_unit_trigger() const;\n")

put(H, H_LISTS_OLD,
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    /// PORT (ArkOS speed, wpc): the two lists below as a shared snapshot the machine keeps\n"
    "    /// between calls. Never changed while anyone holds it, so a range-for over the returned\n"
    "    /// list sees the views as they were at the call, as the vector returned by value did.\n"
    "    class UnitTriggerList {\n"
    "    public:\n"
    "        using Views = std::vector<UnitTriggerView>;\n"
    "        UnitTriggerList() = default;\n"
    "        explicit UnitTriggerList(std::shared_ptr<const Views> views)\n"
    "            : views_(std::move(views)) {}\n"
    "        const UnitTriggerView* begin() const { return views_ ? views_->data() : nullptr; }\n"
    "        const UnitTriggerView* end() const {\n"
    "            return views_ ? views_->data() + views_->size() : nullptr;\n"
    "        }\n"
    "        size_t size() const { return views_ ? views_->size() : 0; }\n"
    "        bool empty() const { return size() == 0; }\n"
    "        const UnitTriggerView& operator[](size_t i) const { return (*views_)[i]; }\n"
    "        const UnitTriggerView& front() const { return views_->front(); }\n"
    "        // NOLINTNEXTLINE(google-explicit-constructor): callers that kept the vector.\n"
    "        operator Views() const { return views_ ? *views_ : Views{}; }\n"
    "\n"
    "    private:\n"
    "        std::shared_ptr<const Views> views_;\n"
    "    };\n"
    "    /// The enabled ones.\n"
    "    UnitTriggerList unit_triggers() const;\n"
    "    /// Every one, enabled or not: `CTriggerUnit::update`\n"
    "    /// does not ask.\n"
    "    UnitTriggerList every_unit_trigger() const;\n"
    "#else\n" + H_LISTS_OLD + "#endif\n")

H_SHAPE_OLD = (
    "        std::shared_ptr<const SpawnerList> spawners;\n"
    "    };\n"
    "    mutable ShapeCache shape_cache_;\n")

put(H, H_SHAPE_OLD,
    "        std::shared_ptr<const SpawnerList> spawners;\n"
    "        /// PORT (ArkOS speed, wpc): the places in `objects_` of the `Unit Trigger`s and of\n"
    "        /// the monsters, in order (a node's type is fixed once placed).\n"
    "        std::vector<uint32_t> trigger_idx;\n"
    "        std::vector<uint32_t> monster_idx;\n"
    "    };\n"
    "    mutable ShapeCache shape_cache_;\n"
    "    /// PORT (ArkOS speed, wpc): the last snapshots unit_triggers() (enabled ones) and\n"
    "    /// every_unit_trigger() handed out, checked against the objects at every call.\n"
    "    mutable std::shared_ptr<std::vector<UnitTriggerView>> wpc_enabled_triggers_;\n"
    "    mutable std::shared_ptr<std::vector<UnitTriggerView>> wpc_all_triggers_;\n"
    "    UnitTriggerList wpc_trigger_list(const ShapeCache& s, bool enabled_only) const;\n"
    "    /// The original walk of `objects_` (the lists as upstream builds them).\n"
    "    std::vector<UnitTriggerView> wpc_scan_triggers(bool enabled_only) const;\n"
    "    void wpc_check_triggers(const UnitTriggerList& got, bool enabled_only) const;\n"
    "    /// TL_WPC_OFF's parts of this round (comma list), read once; TL_WPC_CHECK=1.\n"
    "    static constexpr unsigned kWpcTriggers = 1u;\n"
    "    static constexpr unsigned kWpcChars = 2u;\n"
    "    static constexpr unsigned kWpcMisc = 4u;\n"
    "    static bool wpc_part(unsigned part);\n"
    "    static bool wpc_check();\n"
    "    static void wpc_chars_walk();\n"
    "    static void wpc_chars_resync();\n"
    "    static void wpc_chars_mismatch(size_t after, size_t got, size_t want);\n"
    "    /// One '  wpc r2:' line every 5 s (called once per machine update).\n"
    "    static void wpc_report_tick();\n")

# ---------------------------------------------------------------------------
# script.cpp
# ---------------------------------------------------------------------------
C = "src/core/script.cpp"

put(C,
    "#include <cstdlib>\n#include <limits>\n#include <tuple>\n",
    "#include <cstdlib>\n#include <cstring>\n#include <limits>\n#include <tuple>\n"
    "#if defined(TL_PLATFORM_ARKOS)\n#include <chrono>\n#endif\n")

put(C,
    "    s.sounds = false;\n"
    "    static SpawnerList scratch;\n",
    "    s.sounds = false;\n"
    "    s.trigger_idx.clear();\n"
    "    s.monster_idx.clear();\n"
    "    static SpawnerList scratch;\n")

put(C,
    "        if (o.type == type::kSound) s.sounds = true;\n",
    "        if (o.type == type::kSound) s.sounds = true;\n"
    "        if (o.type == type::kUnitTrigger)\n"
    "            s.trigger_idx.push_back(static_cast<uint32_t>(&o - objects_.data()));\n"
    "        if (o.type == type::kMonster)\n"
    "            s.monster_idx.push_back(static_cast<uint32_t>(&o - objects_.data()));\n")

TRIGGERS_OLD = (
    "// PORT: the level's `Unit Trigger` nodes, for the renderer.\n"
    "std::vector<LevelScript::UnitTriggerView> LevelScript::every_unit_trigger() const {\n"
    "    std::vector<UnitTriggerView> out;\n"
    "    if (unit_trigger_objects_ == 0) return out;\n"
    "    for (const Object& o : objects_) {\n"
    "        if (o.type != type::kUnitTrigger) continue;\n"
    "        UnitTriggerView view;\n"
    "        view.id = o.id;\n"
    "        view.unit = o.unit;\n"
    "        view.at = o.position;\n"
    "        view.loop_style = o.trigger_loop_style;\n"
    "        view.armed = o.trigger_armed;\n"
    "        view.state = o.trigger_state;\n"
    "        view.first = o.trigger_first;\n"
    "        view.last = o.trigger_last;\n"
    "        out.push_back(view);\n"
    "    }\n"
    "    return out;\n"
    "}\n"
    "\n"
    "// PORT: one `Unit Trigger` node, for the renderer.\n"
    "bool LevelScript::unit_trigger(int64_t id, UnitTriggerView& out) const {\n"
    "    for (const UnitTriggerView& view : every_unit_trigger()) {\n"
    "        if (view.id != id) continue;\n"
    "        out = view;\n"
    "        return true;\n"
    "    }\n"
    "    return false;\n"
    "}\n"
    "\n"
    "// PORT: this machine's `Unit Trigger` nodes, for the renderer.\n"
    "std::vector<LevelScript::UnitTriggerView> LevelScript::unit_triggers() const {\n"
    "    std::vector<UnitTriggerView> out;\n"
    "    if (unit_trigger_objects_ == 0) return out;\n"
    "    for (const Object& o : objects_) {\n"
    "        if (o.type != type::kUnitTrigger || !o.enabled) continue;\n"
    "        UnitTriggerView view;\n"
    "        view.id = o.id;\n"
    "        view.unit = o.unit;\n"
    "        view.at = o.position;\n"
    "        view.loop_style = o.trigger_loop_style;\n"
    "        view.armed = o.trigger_armed;\n"
    "        view.state = o.trigger_state;\n"
    "        view.first = o.trigger_first;\n"
    "        view.last = o.trigger_last;\n"
    "        out.push_back(view);\n"
    "    }\n"
    "    return out;\n"
    "}\n")

TRIGGERS_NEW = r'''#if defined(TL_PLATFORM_ARKOS)
namespace {
// PORT (ArkOS speed, wpc round 2): counters for the '  wpc r2:' line.
unsigned long long g_wpc2_list_reused = 0;
unsigned long long g_wpc2_list_rewritten = 0;
unsigned long long g_wpc2_list_new = 0;
unsigned long long g_wpc2_lookups = 0;
unsigned long long g_wpc2_chars_walks = 0;
unsigned long long g_wpc2_chars_resyncs = 0;
unsigned long long g_wpc2_mismatches = 0;

// Equal bits: a float copied from the object is the float the snapshot holds.
bool wpc_same_bits(float a, float b) {
    uint32_t x = 0;
    uint32_t y = 0;
    std::memcpy(&x, &a, sizeof x);
    std::memcpy(&y, &b, sizeof y);
    return x == y;
}

// The view the original would build from `o` (every field it copies).
template <class View, class Obj>
bool wpc_view_is(const View& v, const Obj& o) {
    return v.id == o.id && v.unit == o.unit && wpc_same_bits(v.at.x, o.position.x) &&
           wpc_same_bits(v.at.y, o.position.y) && wpc_same_bits(v.at.z, o.position.z) &&
           v.loop_style == o.trigger_loop_style && v.armed == o.trigger_armed &&
           v.state == o.trigger_state && v.first == o.trigger_first && v.last == o.trigger_last;
}

template <class View, class Obj>
void wpc_view_set(View& v, const Obj& o) {
    v.id = o.id;
    v.unit = o.unit;  // reuses the string's buffer
    v.at = o.position;
    v.loop_style = o.trigger_loop_style;
    v.armed = o.trigger_armed;
    v.state = o.trigger_state;
    v.first = o.trigger_first;
    v.last = o.trigger_last;
}

template <class View>
bool wpc_views_same(const View& a, const View& b) {
    return a.id == b.id && a.unit == b.unit && wpc_same_bits(a.at.x, b.at.x) &&
           wpc_same_bits(a.at.y, b.at.y) && wpc_same_bits(a.at.z, b.at.z) &&
           a.loop_style == b.loop_style && a.armed == b.armed && a.state == b.state &&
           a.first == b.first && a.last == b.last;
}

// The first few mismatches are logged; all are counted.
bool wpc_mismatch() {
    ++g_wpc2_mismatches;
    return g_wpc2_mismatches <= 8;
}
}  // namespace

// PORT (ArkOS speed, wpc round 2): TL_WPC_OFF as a comma list: '1' or 'all' or 'r2' turn this
// round off ('1' also drops round 1's shape cache, which this round needs), 'triggers',
// 'chars', 'misc' one part. Read once.
bool LevelScript::wpc_part(unsigned part) {
    static const unsigned on = [] {
        unsigned bits = kWpcTriggers | kWpcChars | kWpcMisc;
        const char* v = std::getenv("TL_WPC_OFF");
        if (v == nullptr) return bits;
        const std::string list(v);
        size_t p = 0;
        while (p <= list.size()) {
            size_t q = list.find(',', p);
            if (q == std::string::npos) q = list.size();
            std::string t = list.substr(p, q - p);
            while (!t.empty() && t.front() == ' ') t.erase(t.begin());
            while (!t.empty() && t.back() == ' ') t.pop_back();
            if (t == "1" || t == "all" || t == "r2") bits = 0;
            else if (t == "triggers") bits &= ~kWpcTriggers;
            else if (t == "chars") bits &= ~kWpcChars;
            else if (t == "misc") bits &= ~kWpcMisc;
            p = q + 1;
        }
        return bits;
    }();
    return (on & part) != 0;
}

// PORT (ArkOS speed, wpc round 2): TL_WPC_CHECK=1 runs the original scans beside the caches.
bool LevelScript::wpc_check() {
    static const bool on = [] {
        const char* v = std::getenv("TL_WPC_CHECK");
        return v != nullptr && v[0] == '1';
    }();
    return on;
}

void LevelScript::wpc_chars_walk() { ++g_wpc2_chars_walks; }
void LevelScript::wpc_chars_resync() { ++g_wpc2_chars_resyncs; }
void LevelScript::wpc_chars_mismatch(size_t after, size_t got, size_t want) {
    if (wpc_mismatch()) {
        TL_LOG_ERROR("wpc check: update_characters after %zu went to %zu, the scan to %zu", after,
                     got, want);
    }
}

void LevelScript::wpc_report_tick() {
    static unsigned calls = 0;
    static std::chrono::steady_clock::time_point next{};
    if ((++calls & 63u) != 0) return;
    const auto now = std::chrono::steady_clock::now();
    if (now < next) return;
    const bool first = next == std::chrono::steady_clock::time_point{};
    next = now + std::chrono::seconds(5);
    if (first) return;
    TL_LOG_INFO("  wpc r2: trigger lists %llu reused, %llu rewritten, %llu new; %llu lookups; "
                "monster walks %llu, %llu resyncs; check %s, %llu mismatches",
                g_wpc2_list_reused, g_wpc2_list_rewritten, g_wpc2_list_new, g_wpc2_lookups,
                g_wpc2_chars_walks, g_wpc2_chars_resyncs, wpc_check() ? "on" : "off",
                g_wpc2_mismatches);
}

// PORT: the level's `Unit Trigger` nodes as upstream walks `objects_` for them.
std::vector<LevelScript::UnitTriggerView> LevelScript::wpc_scan_triggers(bool enabled_only) const {
    std::vector<UnitTriggerView> out;
    if (unit_trigger_objects_ == 0) return out;
    for (const Object& o : objects_) {
        if (o.type != type::kUnitTrigger || (enabled_only && !o.enabled)) continue;
        UnitTriggerView view;
        view.id = o.id;
        view.unit = o.unit;
        view.at = o.position;
        view.loop_style = o.trigger_loop_style;
        view.armed = o.trigger_armed;
        view.state = o.trigger_state;
        view.first = o.trigger_first;
        view.last = o.trigger_last;
        out.push_back(view);
    }
    return out;
}

// PORT (ArkOS speed, wpc round 2): the kept snapshot when every trigger object still reads as
// it does, else the snapshot made again (in place only when nobody else holds it).
LevelScript::UnitTriggerList LevelScript::wpc_trigger_list(const ShapeCache& s,
                                                           bool enabled_only) const {
    std::shared_ptr<std::vector<UnitTriggerView>>& slot =
        enabled_only ? wpc_enabled_triggers_ : wpc_all_triggers_;
    if (slot) {
        const std::vector<UnitTriggerView>& kept = *slot;
        size_t k = 0;
        bool same = true;
        for (const uint32_t i : s.trigger_idx) {
            const Object& o = objects_[i];
            if (enabled_only && !o.enabled) continue;
            if (k == kept.size() || !wpc_view_is(kept[k], o)) {
                same = false;
                break;
            }
            ++k;
        }
        if (same && k == kept.size()) {
            ++g_wpc2_list_reused;
            return UnitTriggerList(slot);
        }
    }
    if (!slot || slot.use_count() != 1) {
        // A loop elsewhere may still be walking the old one: it keeps it.
        slot = std::make_shared<std::vector<UnitTriggerView>>();
        ++g_wpc2_list_new;
    } else {
        ++g_wpc2_list_rewritten;
    }
    std::vector<UnitTriggerView>& views = *slot;
    size_t n = 0;
    for (const uint32_t i : s.trigger_idx) {
        const Object& o = objects_[i];
        if (enabled_only && !o.enabled) continue;
        if (n == views.size()) views.emplace_back();
        wpc_view_set(views[n], o);
        ++n;
    }
    views.resize(n);
    return UnitTriggerList(slot);
}

// PORT (ArkOS speed, wpc round 2): TL_WPC_CHECK: the list against the original walk.
void LevelScript::wpc_check_triggers(const UnitTriggerList& got, bool enabled_only) const {
    const std::vector<UnitTriggerView> want = wpc_scan_triggers(enabled_only);
    bool same = got.size() == want.size();
    for (size_t k = 0; same && k < want.size(); ++k) same = wpc_views_same(got[k], want[k]);
    if (!same && wpc_mismatch()) {
        TL_LOG_ERROR("wpc check: %s differs: %zu views, the scan %zu",
                     enabled_only ? "unit_triggers()" : "every_unit_trigger()", got.size(),
                     want.size());
    }
}

// PORT: the level's `Unit Trigger` nodes, for the renderer.
LevelScript::UnitTriggerList LevelScript::every_unit_trigger() const {
    if (unit_trigger_objects_ == 0) return UnitTriggerList();
    UnitTriggerList got;
    if (const ShapeCache* s = wpc_part(kWpcTriggers) ? shape() : nullptr) {
        got = wpc_trigger_list(*s, false);
    } else {
        got = UnitTriggerList(
            std::make_shared<const std::vector<UnitTriggerView>>(wpc_scan_triggers(false)));
    }
    if (wpc_check()) wpc_check_triggers(got, false);
    return got;
}

// PORT: one `Unit Trigger` node, for the renderer.
bool LevelScript::unit_trigger(int64_t id, UnitTriggerView& out) const {
    const ShapeCache* s =
        (unit_trigger_objects_ != 0 && wpc_part(kWpcTriggers)) ? shape() : nullptr;
    if (s == nullptr) {
        for (const UnitTriggerView& view : every_unit_trigger()) {
            if (view.id != id) continue;
            out = view;
            return true;
        }
        return false;
    }
    // The first trigger object at `id`: the first match of every_unit_trigger().
    ++g_wpc2_lookups;
    const Object* found = nullptr;
    for (const uint32_t i : s->trigger_idx) {
        if (objects_[i].id != id) continue;
        found = &objects_[i];
        break;
    }
    if (wpc_check()) {
        const std::vector<UnitTriggerView> want = wpc_scan_triggers(false);
        const UnitTriggerView* first = nullptr;
        for (const UnitTriggerView& view : want) {
            if (view.id != id) continue;
            first = &view;
            break;
        }
        const bool same = (found == nullptr) == (first == nullptr) &&
                          (found == nullptr || wpc_view_is(*first, *found));
        if (!same && wpc_mismatch()) {
            TL_LOG_ERROR("wpc check: unit_trigger(%lld) differs", static_cast<long long>(id));
        }
    }
    if (found == nullptr) return false;
    wpc_view_set(out, *found);
    return true;
}

// PORT: this machine's `Unit Trigger` nodes, for the renderer.
LevelScript::UnitTriggerList LevelScript::unit_triggers() const {
    if (unit_trigger_objects_ == 0) return UnitTriggerList();
    UnitTriggerList got;
    if (const ShapeCache* s = wpc_part(kWpcTriggers) ? shape() : nullptr) {
        got = wpc_trigger_list(*s, true);
    } else {
        got = UnitTriggerList(
            std::make_shared<const std::vector<UnitTriggerView>>(wpc_scan_triggers(true)));
    }
    if (wpc_check()) wpc_check_triggers(got, true);
    return got;
}
#else
'''

put(C, TRIGGERS_OLD, TRIGGERS_NEW + TRIGGERS_OLD + "#endif\n")

# ---------------------------------------------------------------------------
# script_characters.cpp: update_characters walks the monster indices
# ---------------------------------------------------------------------------
CH = "src/core/script_characters.cpp"

put(CH, '#include "core/section_profile.h"\n\n#include <cctype>\n',
    '#include "core/section_profile.h"\n\n#include <algorithm>\n#include <cctype>\n')

CHARS_OLD = (
    "    // NOLINTNEXTLINE(modernize-loop-convert): an update can add or delete characters.\n"
    "    for (size_t i = 0; i < objects_.size(); ++i) {\n")

CHARS_NEW = r'''#if defined(TL_PLATFORM_ARKOS)
    wpc_report_tick();
    // PORT (ArkOS speed, wpc 'chars'): the monsters' places from the shape cache instead of a
    // test of every object. The list is taken again whenever objects_ changed during an
    // update, going on at the first monster above `i`: the index `++i` reaches in the original.
    const ShapeCache* wpc_shape = wpc_part(kWpcChars) ? shape() : nullptr;
    const bool wpc_checking = wpc_shape != nullptr && wpc_check();
    uint64_t wpc_version = 0;
    const Object* wpc_data = nullptr;
    size_t wpc_size = 0;
    size_t wpc_k = 0;
    const auto wpc_take = [&](size_t from) -> size_t {
        wpc_shape = shape();
        wpc_version = objects_version_;
        wpc_data = objects_.data();
        wpc_size = objects_.size();
        const std::vector<uint32_t>& idx = wpc_shape->monster_idx;
        wpc_k = static_cast<size_t>(std::lower_bound(idx.begin(), idx.end(), from) - idx.begin());
        return wpc_k < idx.size() ? idx[wpc_k] : objects_.size();
    };
    const auto wpc_plain = [&](size_t from) -> size_t {
        while (from < objects_.size() && objects_[from].type != type::kMonster) ++from;
        return from;
    };
    const auto wpc_next = [&](size_t i) -> size_t {
        if (wpc_shape == nullptr) return i + 1;
        size_t next = 0;
        if (objects_version_ != wpc_version || objects_.data() != wpc_data ||
            objects_.size() != wpc_size) {
            wpc_chars_resync();
            next = wpc_take(i + 1);
        } else {
            ++wpc_k;
            const std::vector<uint32_t>& idx = wpc_shape->monster_idx;
            next = wpc_k < idx.size() ? idx[wpc_k] : objects_.size();
        }
        if (wpc_checking) {
            const size_t want = wpc_plain(i + 1);
            if (next != want) wpc_chars_mismatch(i, next, want);
        }
        return next;
    };
    size_t wpc_first = 0;
    if (wpc_shape != nullptr) {
        wpc_chars_walk();
        wpc_first = wpc_take(0);
        if (wpc_checking) {
            const size_t want = wpc_plain(0);
            if (wpc_first != want) wpc_chars_mismatch(0, wpc_first, want);
        }
    }
    // NOLINTNEXTLINE(modernize-loop-convert): an update can add or delete characters.
    for (size_t i = wpc_first; i < objects_.size(); i = wpc_next(i)) {
#else
'''

put(CH, CHARS_OLD, CHARS_NEW + CHARS_OLD + "#endif\n")

# ---------------------------------------------------------------------------
# script_units.cpp: idle_mimics / units_with_effects
# ---------------------------------------------------------------------------
U = "src/core/script_units.cpp"

put(U,
    "std::vector<int64_t> LevelScript::units_with_effects() const {\n"
    "    std::vector<int64_t> out;\n",
    "std::vector<int64_t> LevelScript::units_with_effects() const {\n"
    "    std::vector<int64_t> out;\n"
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    // PORT (ArkOS speed, wpc 'misc'): no characters, none holds an effect manager.\n"
    "    if (characters_.empty() && wpc_part(kWpcMisc)) return out;\n"
    "#endif\n")

MIMICS_OLD = (
    "    // visible (`+0x81`) and enabled (vtable +0x48).\n"
    "    std::vector<UnitTriggerView> out;\n")

put(U, MIMICS_OLD,
    MIMICS_OLD +
    "#if defined(TL_PLATFORM_ARKOS)\n"
    "    // PORT (ArkOS speed, wpc 'misc'): no characters, no mimic; MIMICIDLE is read before the\n"
    "    // node is looked up (pure reads: the same answer).\n"
    "    if (wpc_part(kWpcMisc)) {\n"
    "        if (characters_.empty()) return out;\n"
    "        for (int64_t id : character_order_) {\n"
    "            const Character* c = character(id);\n"
    "            if (c == nullptr || !c->mimic_idle) continue;\n"
    "            const Object* o = find(id);\n"
    "            if (o == nullptr) continue;\n"
    "            if (!o->visible || !o->enabled || dead_.count(id) != 0 || inactive_.count(id) != 0)\n"
    "                continue;\n"
    "            out.push_back(UnitTriggerView{id, o->unit, feet_of(*c)});\n"
    "        }\n"
    "        return out;\n"
    "    }\n"
    "#endif\n")
