#!/usr/bin/env python3
"""Torchlight for the RG353V: makes the handheld's changes to YOUR OWN Xbox 360 pak.zip.

Run by setup.sh on the first start (python 3.7 and Pillow, as ArkOS has them). It reads five files from the
archive and writes changed copies of them into <work dir>/new/ (same names); setup.sh then puts them back into
pak.zip with `zip`. The originals go to <work dir>/original.zip (setup.sh keeps it as setup/original.zip).

  - the button icons (media/UI/icons2/widgets1.dds, widgets.dds): the Xbox buttons repainted as the RG353V's,
    by place: bottom B, right A, left Y, top X, the shoulders L1 / R1 / L2 / R2. The pictures are this port's
    own drawings (tiles/*.png), pasted over the Xbox ones;
  - How To Play's controller picture (ratings.dds): the RG353V drawn in the Xbox pad's place (tiles/ratings-0.png);
  - the texts that name Xbox buttons (media/GLOBALS.DAT.adm, media/UI/skills.layout): "Press A when the circle"
    -> "Press B ...", LB / RB -> L1 / R1. Each replacement keeps the text's length.

Nothing of the game is in this port: every changed file is made here, from the archive you copied in.

usage: patch_pak.py <pak.zip> <tiles dir> <work dir>
exit:  0 changed files written / 3 already done (nothing to do) / 1 not an Xbox 360 pak.zip / 2 error
"""
import io
import json
import zlib
import os
import sys
import zipfile

PAK, TILES, WORK = sys.argv[1], sys.argv[2], sys.argv[3]

# (entry, CRC-32 in the Xbox 360 release, CRC-32 after this script)
ENTRIES = [
    ("media/UI/icons2/widgets1.dds", 0x539DE8E7, 0x79D8A69B),
    ("media/UI/icons2/widgets.dds", 0xDE9F967E, 0xB044A127),
    ("media/UI/icons2/ratings.dds", 0xEE43E056, 0xF29AAC6F),
    ("media/GLOBALS.DAT.adm", 0x78E3DB30, 0x31A26C17),
    ("media/UI/skills.layout", 0x0CB23EB7, 0x14BC3A32),
]
# The pictures: (entry, x, y, tile) - each tile replaces that rectangle of the 1024 x 1024 sheet.
TILE_PLACES = [
    ("media/UI/icons2/widgets1.dds", 907, 654, "widgets1-0.png"),  # bottom face button: B
    ("media/UI/icons2/widgets1.dds", 861, 654, "widgets1-1.png"),  # right: A
    ("media/UI/icons2/widgets1.dds", 884, 654, "widgets1-2.png"),  # left: Y
    ("media/UI/icons2/widgets1.dds", 838, 654, "widgets1-3.png"),  # top: X
    ("media/UI/icons2/widgets1.dds", 547, 995, "widgets1-4.png"),  # left bumper: L1
    ("media/UI/icons2/widgets1.dds", 505, 995, "widgets1-5.png"),  # right bumper: R1
    ("media/UI/icons2/widgets1.dds", 992, 1, "widgets1-6.png"),    # left trigger: L2
    ("media/UI/icons2/widgets.dds", 976, 582, "widgets-0.png"),    # right trigger: R2
    ("media/UI/icons2/ratings.dds", 640, 365, "ratings-0.png"),    # How To Play: the RG353V
]
# UTF-16 texts, (old, new) of the same length.
TEXTS = {
    "media/GLOBALS.DAT.adm": [
        ("Press A when the circle", "Press B when the circle"),
        ("pressing LB", "pressing L1"),
        ("pressing RB", "pressing R1"),
        ("Press RB and LB", "Press R1 and L1"),
    ],
    "media/UI/skills.layout": [
        ("press A", "press B"),
    ],
}
# An uncompressed 32-bit BGRA DDS header, 1024 x 1024, no mipmaps (what the sheets are written as).
DDS_HEADER = bytes.fromhex(
    "444453207c0000000f100000000400000004000000100000000000000000000000000000000000000000000000000000"
    "00000000000000000000000000000000000000000000000000000000200000004100000000000000200000000000ff00"
    "00ff0000ff000000000000ff0010000000000000000000000000000000000000")


def main():
    try:
        z = zipfile.ZipFile(PAK)
    except Exception as e:  # not a zip at all
        print("not a zip archive: %s" % e)
        return 1
    infos = {i.filename.lower(): i for i in z.infolist()}
    if "media/ui/hud_xenon.layout" not in infos:
        print("no media/UI/hud_xenon.layout: not the Xbox 360 release's pak.zip (a PC Pak.zip?)")
        return 1
    missing = [e for e, _, _ in ENTRIES if e.lower() not in infos]
    if missing:
        print("missing from the archive: %s" % ", ".join(missing))
        return 1

    crcs = {e: infos[e.lower()].CRC for e, _, _ in ENTRIES}
    if all(crcs[e] == done for e, _, done in ENTRIES):
        print("already the RG353V's")
        return 3
    known = all(crcs[e] in (orig, done) for e, orig, done in ENTRIES)
    if not known:
        print("note: a pak.zip this script wasn't made with; changing it anyway")

    from PIL import Image  # (only now: an unusable archive is reported without it)

    report = []
    os.makedirs(WORK, exist_ok=True)
    originals = zipfile.ZipFile(os.path.join(WORK, "original.zip"), "w", zipfile.ZIP_DEFLATED)
    for entry, orig_crc, done_crc in ENTRIES:
        info = infos[entry.lower()]
        name = info.filename  # (the archive's own spelling)
        data = z.read(info)
        originals.writestr(name, data)
        if crcs[entry] == done_crc:
            report.append("%s: already changed" % name)
            continue
        if entry.endswith(".dds"):
            sheet = Image.open(io.BytesIO(data)).convert("RGBA")
            if sheet.size != (1024, 1024):
                print("%s is %dx%d, not 1024x1024" % (name, sheet.size[0], sheet.size[1]))
                return 2
            for e, x, y, tile in TILE_PLACES:
                if e == entry:
                    sheet.paste(Image.open(os.path.join(TILES, tile)).convert("RGBA"), (x, y))
            data = DDS_HEADER + sheet.tobytes("raw", "BGRA")
            report.append("%s: %s" % (name, "the RG353V drawn in How To Play" if "ratings" in entry
                                         else "the RG353V's buttons drawn in"))
        else:
            for old, new in TEXTS[entry]:
                o, n = old.encode("utf-16-le"), new.encode("utf-16-le")
                count = data.count(o)
                data = data.replace(o, n)
                report.append("%s: '%s' -> '%s' x%d" % (name, old, new, count))
        out = os.path.join(WORK, "new", name)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(data)
        crc = zlib.crc32(data) & 0xFFFFFFFF
        if known and crc != done_crc:
            report.append("  (CRC %08x, expected %08x)" % (crc, done_crc))
    originals.close()
    with open(os.path.join(WORK, "entries.json"), "w") as f:
        json.dump([infos[e.lower()].filename for e, _, _ in ENTRIES], f)
    print("\n".join(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
