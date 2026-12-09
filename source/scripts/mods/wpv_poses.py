"""wpc round 5 (PERF.md), ArkOS only: half-rate skeletal poses for units away from the hero while
the frame-budget governor is engaged (tag "r5pose", TL_WPC_OFF=1/all/r5/r5pose turns it off).

No text edits: the whole change is in full-file copies of files wpc owns, under arkos-wip/wpc/
(src/render/renderer_poses.cpp, src/render/pose_pass.h, new src/core/wpc_r5_switch.h). No shared
mod edits those two render files, so the copies replace the upstream ones as they are. This script
only checks that the copies are in place (an overlay that did not land would build today's path).
"""
import sys

from _modlib import ROOT

text = (ROOT / "src/render/renderer_poses.cpp").read_text(encoding="utf-8")
if "decide_holds(" not in text or not (ROOT / "src/core/wpc_r5_switch.h").exists():
    sys.exit("wpc.py: the arkos-wip/wpc overlay (r5pose) is not in the tree")
