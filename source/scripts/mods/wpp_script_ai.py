"""wpc round 4: the AI's near list kept between calls, and script events moved into the outbox
(ArkOS only). Identical results; TL_WPC_CHECK=1 compares with the upstream walk.

1. 'r4ai': LevelScript::near_list_order() (`CLevel +0x54`, every character of every machine of
   the level newest first, the player at its join) built a pair vector, looked every id's stamp
   up in a hash map, stable-sorted it and copied it out at EVERY call: once per target search
   (find_within_view: idle sight, berserk, choose_attack_hand, the weapon missile's aim, skills),
   per area blow, per getActiveCharactersAtPosition and per instant damage shape: O(n log n)
   per call, O(n^2 log n) per frame in a swarm. Now a snapshot (shared, immutable) is kept and
   handed out again while its inputs are unchanged. Inputs: each machine's character_order_ and
   character_stamps_ and the first machine's player_stamp_; they change only in make_character,
   forget_character, LevelScript's reset and the player's join, each of which bumps a global
   epoch. The key is that epoch + the list of machines (pointer, character_order_.data(),
   .size()) + the first machine's player_stamp_, so a machine copied, moved, added or dropped
   (an address or a buffer that differs) makes it again. A caller holding the list keeps its
   snapshot (as it kept the vector returned by value).
2. 'r4events': the per-character events built each frame (MoveUnit, gait Animation, Opacity,
   SetVisible, CastShadows, DamageText) are moved into the outbox instead of copied (each a
   ScriptEvent of four strings and a vector; `e` is not read after).

Switch (arkos-wip/wpc/src/core/wpc_r4_switch.h): TL_WPC_OFF '1'/'all'/'r4' = all off, 'r4ai',
'r4events' one part. TL_WPC_CHECK=1: every near_list_order() also runs the upstream walk and
logs the first 8 differences.
"""
from _modlib import ROOT, edit


def put(rel, old, new):
    """edit() for an insertion whose new text contains the old: skipped when already applied."""
    if new in (ROOT / rel).read_text(encoding="utf-8"):
        return
    edit(rel, old, new)


A = "#if defined(TL_PLATFORM_ARKOS)\n"
E = "#endif\n"
BUMP = A + "    wpc_r4_near_bump();\n" + E

H = "src/core/script.h"
C = "src/core/script.cpp"
U = "src/core/script_units.cpp"
CH = "src/core/script_characters.cpp"

# ---------------------------------------------------------------------------
# script.h: the near list as a kept snapshot
# ---------------------------------------------------------------------------
NEAR_DECL = "    std::vector<UnitRef> near_list_order() const;\n"
put(H, NEAR_DECL,
    A +
    "    /// PORT (ArkOS speed, wpc r4ai): the near list as a shared snapshot kept between calls\n"
    "    /// and made again only when a machine's characters, their stamps or the machines\n"
    "    /// themselves changed. Never changed while held: a range-for over it sees the list as\n"
    "    /// it was at the call, as the vector returned by value did.\n"
    "    class NearList {\n"
    "    public:\n"
    "        NearList() = default;\n"
    "        explicit NearList(std::shared_ptr<const std::vector<UnitRef>> list)\n"
    "            : list_(std::move(list)) {}\n"
    "        const UnitRef* begin() const { return list_ ? list_->data() : nullptr; }\n"
    "        const UnitRef* end() const { return list_ ? list_->data() + list_->size() : nullptr; }\n"
    "        size_t size() const { return list_ ? list_->size() : 0; }\n"
    "\n"
    "    private:\n"
    "        std::shared_ptr<const std::vector<UnitRef>> list_;\n"
    "    };\n"
    "    NearList near_list_order() const;\n"
    "    /// The upstream walk (the list made afresh).\n"
    "    std::vector<UnitRef> wpc_near_scan() const;\n"
    "#else\n" + NEAR_DECL + E)

# ---------------------------------------------------------------------------
# script_units.cpp: the snapshot, and the epoch bumped where the inputs change
# ---------------------------------------------------------------------------
put(U, '#include "core/section_profile.h"\n',
    '#include "core/section_profile.h"\n' + A + '#include "core/wpc_r4_switch.h"\n' + E)

NEAR_DEF = "std::vector<LevelScript::UnitRef> LevelScript::near_list_order() const {\n"
NEAR_NEW = r'''#if defined(TL_PLATFORM_ARKOS)
// PORT (ArkOS speed, wpc r4ai): the near list handed out again while the epoch (bumped by
// make_character, forget_character, the reset and the player's join: the only writers of
// character_order_, character_stamps_ and player_stamp_), the machines (address, order buffer,
// count) and the first machine's player stamp are those it was made from.
LevelScript::NearList LevelScript::near_list_order() const {
    if (!wpc_r4_ai()) {
        return NearList(std::make_shared<const std::vector<UnitRef>>(wpc_near_scan()));
    }
    struct Key {
        const LevelScript* machine;
        const int64_t* order;
        size_t size;
    };
    struct Memo {
        bool valid = false;
        uint64_t epoch = 0;
        uint64_t player_stamp = 0;
        std::vector<Key> machines;
        std::shared_ptr<const std::vector<UnitRef>> list;
    };
    thread_local Memo memo;
    const uint64_t epoch = wpc_r4_near_epoch().load(std::memory_order_relaxed);
    bool same = memo.valid && memo.epoch == epoch;
    size_t n = 0;
    uint64_t player_stamp = std::numeric_limits<uint64_t>::max();
    for (const LevelScript* machine : level_machines()) {
        if (n == 0) player_stamp = machine->player_stamp_;
        if (same) {
            same = n < memo.machines.size() && memo.machines[n].machine == machine &&
                   memo.machines[n].order == machine->character_order_.data() &&
                   memo.machines[n].size == machine->character_order_.size();
        }
        ++n;
    }
    same = same && n == memo.machines.size() && memo.player_stamp == player_stamp;
    if (!same) {
        memo.valid = false;
        memo.machines.clear();
        for (const LevelScript* machine : level_machines()) {
            memo.machines.push_back(
                Key{machine, machine->character_order_.data(), machine->character_order_.size()});
        }
        memo.list = std::make_shared<const std::vector<UnitRef>>(wpc_near_scan());
        memo.epoch = epoch;
        memo.player_stamp = player_stamp;
        memo.valid = true;
    }
    if (wpc_r4_check()) {
        const std::vector<UnitRef> want = wpc_near_scan();
        const std::vector<UnitRef>& got = *memo.list;
        size_t at = 0;
        while (at < want.size() && at < got.size() && want[at] == got[at]) ++at;
        if ((at != want.size() || at != got.size()) && wpc_r4_mismatch()) {
            TL_LOG_ERROR("wpc r4 check: near list differs at %zu (%zu kept, %zu walked, %s)", at,
                         got.size(), want.size(), same ? "reused" : "made");
        }
    }
    return NearList(memo.list);
}

std::vector<LevelScript::UnitRef> LevelScript::wpc_near_scan() const {
#else
''' + NEAR_DEF + E

put(U, NEAR_DEF, NEAR_NEW)

put(U,
    "        character_order_.push_back(o.id);\n"
    "        character_stamps_[o.id] = next_level_stamp();\n",
    "        character_order_.push_back(o.id);\n"
    "        character_stamps_[o.id] = next_level_stamp();\n" + BUMP)

put(U,
    "    character_order_.erase(std::remove(character_order_.begin(), character_order_.end(), id),\n"
    "                           character_order_.end());\n}\n",
    "    character_order_.erase(std::remove(character_order_.begin(), character_order_.end(), id),\n"
    "                           character_order_.end());\n" + BUMP + "}\n")

# ---------------------------------------------------------------------------
# script.cpp: the reset and the player's join bump the epoch
# ---------------------------------------------------------------------------
put(C, '#include "core/active_range.h"\n',
    '#include "core/active_range.h"\n' + A + '#include "core/wpc_r4_switch.h"\n' + E)

put(C,
    "    player_stamp_ = std::numeric_limits<uint64_t>::max();\n"
    "    character_stamps_.clear();\n",
    "    player_stamp_ = std::numeric_limits<uint64_t>::max();\n"
    "    character_stamps_.clear();\n" + BUMP)

put(C,
    "        player_joined_ = character_order_.size();\n"
    "        player_stamp_ = next_level_stamp();\n",
    "        player_joined_ = character_order_.size();\n"
    "        player_stamp_ = next_level_stamp();\n" + A + "        wpc_r4_near_bump();\n" + E)


# ---------------------------------------------------------------------------
# 'r4events': the per-character events moved into the outbox
# ---------------------------------------------------------------------------
def emit(rel, before, indent):
    """`before` + `out.push_back(e);` (the event's last use) becomes a move under the switch."""
    pad = " " * indent
    old = before + pad + "out.push_back(e);\n"
    new = (before + A + pad + "wpc_r4_emit(out, e);\n" + "#else\n" + pad + "out.push_back(e);\n" +
           E)
    put(rel, old, new)


put(CH, '#include "core/section_profile.h"\n',
    '#include "core/section_profile.h"\n' + A + '#include "core/wpc_r4_switch.h"\n' + E)

# emit_character: MoveUnit, then the gait's Animation.
emit(CH,
     "        e.facing = c.facing;\n"
     "        e.turned = turned;\n"
     "        e.running = c.run;\n", 8)
emit(CH,
     "    e.loops = true;\n"
     "    e.text = gait;\n"
     "    e.rate = rate;\n", 4)

# step_opacity, set_character_visible, calculate_active_range (script.cpp).
emit(C,
     "        e.action = ScriptAction::Opacity;\n"
     "        e.node_id = o.id;\n"
     "        e.name = o.name;\n"
     "        e.amount = c.opacity;\n", 8)
emit(C,
     "    // `CSceneNodeObject::setVisible`, `+0x81`.\n"
     "    o.visible = show;\n"
     "    ScriptEvent e;\n"
     "    e.action = ScriptAction::SetVisible;\n"
     "    e.node_id = o.id;\n"
     "    e.name = o.name;\n"
     "    e.on = show;\n", 4)
emit(C,
     "        e.action = ScriptAction::CastShadows;\n"
     "        e.node_id = o.id;\n"
     "        e.name = o.name;\n"
     "        e.on = r.casts_shadow;\n", 8)

# display_unit_damage (script_units.cpp).
emit(U,
     "    e.action = ScriptAction::DamageText;\n"
     "    e.node_id = o.id;\n"
     "    e.name = o.name;\n"
     "    e.unit = o.unit;\n"
     "    e.amount = static_cast<float>(amount);\n"
     "    e.on = c.master_player || alignment_of(o) == UnitStats::Alignment::Friendly;\n", 4)
