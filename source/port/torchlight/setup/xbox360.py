#!/usr/bin/env python3
"""Torchlight for the RG353V: takes the game's files out of YOUR OWN Xbox 360 copy of Torchlight.

An Xbox Live Arcade game is one package file (an STFS "LIVE" or "PIRS" container, its name a long hex number,
found in an Xbox 360 dump under Content/0000000000000000/58410A7E/000D0000/). The game's pak.zip and music/ are
inside it. This finds the package (by its contents, whatever its name or folder) and extracts those two, checking
every block against the package's own SHA-1 hash table. It never writes to the package.

usage: xbox360.py find <folder or file>...      prints the Torchlight package's path; exit 1 if there is none
       xbox360.py extract <package> <out dir>   pak.zip and music/ into <out dir>; exit 0 ok, 2 damaged/failed
(python 3.7, as ArkOS has it; no other modules needed)
"""
import hashlib
import os
import struct
import sys

BLOCK = 0x1000
TORCHLIGHT = 0x58410A7E       # the title ID
ARCADE = 0x000D0000           # content type: an Xbox Live Arcade title (not a title update or a save)


def u24le(b, o):
    return b[o] | (b[o + 1] << 8) | (b[o + 2] << 16)


def u24be(b, o):
    return (b[o] << 16) | (b[o + 1] << 8) | b[o + 2]


class Stfs:
    def __init__(self, path):
        self.f = open(path, "rb")
        h = self.f.read(0xA000)
        self.magic = h[0:4].decode("ascii", "replace")
        if self.magic not in ("LIVE", "PIRS", "CON ") or len(h) < 0xA000:
            raise ValueError("not an Xbox 360 package")
        self.header_size = struct.unpack_from(">I", h, 0x340)[0]
        self.content_type = struct.unpack_from(">I", h, 0x344)[0]
        self.title_id = struct.unpack_from(">I", h, 0x360)[0]
        self.display_name = h[0x411:0x411 + 0x80].decode("utf-16-be", "replace").split("\0")[0]
        vd = 0x379
        self.block_sep = h[vd + 2]
        self.ft_block_count = struct.unpack_from("<H", h, vd + 3)[0]
        self.ft_block = u24le(h, vd + 5)
        # "sex": 0 = one hash table per level (read-only packages, as Torchlight's), 1 = two
        self.sex = (~self.block_sep) & 1
        self.step0 = 0xAB if self.sex == 0 else 0xAC
        self.first_hash = (self.header_size + 0xFFF) & 0xFFFFF000
        self.hash_fail = 0
        self._table_at = -1
        self._table = b""

    def data_block(self, n):
        r = (((n + 0xAA) // 0xAA) << self.sex) + n
        if n < 0xAA:
            return r
        if n < 0x70E4:
            return r + (((n + 0x70E4) // 0x70E4) << self.sex)
        return (1 << self.sex) + r + (((n + 0x70E4) // 0x70E4) << self.sex)

    def level0_hash_block(self, n):
        if n < 0xAA:
            return 0
        num = (n // 0xAA) * self.step0
        num += ((n // 0x70E4) + 1) << self.sex
        if n // 0x70E4 == 0:
            return num
        return num + (1 << self.sex)

    def hash_entry(self, n):
        # (one table per level: Torchlight's package; the hash block is read once for its 170 data blocks)
        at = self.first_hash + (self.level0_hash_block(n) << 12)
        if at != self._table_at:
            self.f.seek(at)
            self._table, self._table_at = self.f.read(BLOCK), at
        e = self._table[(n % 0xAA) * 0x18:(n % 0xAA) * 0x18 + 0x18]
        return e[:20], u24be(e, 21)

    def checked_block(self, n):
        self.f.seek(self.first_hash + (self.data_block(n) << 12))
        d = self.f.read(BLOCK)
        sha, nxt = self.hash_entry(n)
        if hashlib.sha1(d).digest() != sha:
            self.hash_fail += 1
        return d, nxt

    def chain(self, start, count, consecutive):
        n = start
        for _ in range(count):
            d, nxt = self.checked_block(n)
            yield d
            n = n + 1 if consecutive else nxt

    def file_table(self):
        raw = b"".join(self.chain(self.ft_block, self.ft_block_count, False))
        entries = []
        for i in range(0, len(raw), 0x40):
            e = raw[i:i + 0x40]
            flags = e[0x28]
            if flags & 0x3F == 0:
                continue
            entries.append({
                "index": i // 0x40,
                "name": e[:flags & 0x3F].decode("ascii", "replace"),
                "dir": bool(flags & 0x80),
                "consecutive": bool(flags & 0x40),
                "blocks": u24le(e, 0x29),
                "start": u24le(e, 0x2F),
                "parent": struct.unpack_from(">h", e, 0x32)[0],
                "size": struct.unpack_from(">I", e, 0x34)[0],
            })
        by_index = {x["index"]: x for x in entries}
        for x in entries:
            parts, p = [x["name"]], x["parent"]
            while p != -1 and p in by_index:
                parts.insert(0, by_index[p]["name"])
                p = by_index[p]["parent"]
            x["path"] = "/".join(parts)
        return entries


def is_torchlight(path):
    try:
        if os.path.getsize(path) < 50 * 1048576:  # (the package is about 200 MB; skips small files quickly)
            return False
        s = Stfs(path)
        return s.title_id == TORCHLIGHT and s.content_type == ARCADE
    except (OSError, ValueError, struct.error):
        return False


def find(places):
    for place in places:
        if os.path.isfile(place):
            if is_torchlight(place):
                return place
            continue
        for root, dirs, files in os.walk(place):
            dirs.sort()
            for name in sorted(files):
                path = os.path.join(root, name)
                if is_torchlight(path):
                    return path
    return None


def extract(pkg, out):
    s = Stfs(pkg)
    if s.title_id != TORCHLIGHT:
        print("  This package isn't Torchlight (title %08X)." % s.title_id)
        return 2
    wanted = [e for e in s.file_table() if not e["dir"] and
              (e["path"].lower() == "pak.zip" or (e["path"].lower().startswith("music/") and
                                                   e["path"].lower().endswith(".ogg")))]
    if not any(e["path"].lower() == "pak.zip" for e in wanted):
        print("  The package has no pak.zip.")
        return 2
    total = sum(e["size"] for e in wanted) or 1
    done, next_pct = 0, 10
    for e in wanted:
        name = "pak.zip" if e["path"].lower() == "pak.zip" else "music/" + e["path"].split("/")[-1]
        dst = os.path.join(out, name)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        left = e["size"]
        with open(dst, "wb") as w:
            for d in s.chain(e["start"], e["blocks"], e["consecutive"]):
                w.write(d[:min(left, BLOCK)])
                done += min(left, BLOCK)
                left -= BLOCK
                while done * 100 // total >= next_pct and next_pct <= 100:
                    print("  %3d%%" % next_pct)
                    sys.stdout.flush()
                    next_pct += 10
                if left <= 0:
                    break
        if left > 0:
            print("  %s is cut short in the package." % e["path"])
            return 2
    if s.hash_fail:
        print("  %d blocks of the package failed their check: it is damaged." % s.hash_fail)
        return 2
    print("  pak.zip and %d music tracks taken out; every block checked." % (len(wanted) - 1))
    return 0


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "find":
        found = find(sys.argv[2:])
        if found:
            print(found)
            return 0
        return 1
    if len(sys.argv) == 4 and sys.argv[1] == "extract":
        try:
            return extract(sys.argv[2], sys.argv[3])
        except (OSError, ValueError, struct.error) as ex:
            print("  Couldn't read the package: %s" % ex)
            return 2
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
