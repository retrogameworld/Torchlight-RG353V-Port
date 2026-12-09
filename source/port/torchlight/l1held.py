# Whether L1 (BTN_TL, any controller) is held right now: exit 0 if so, else 1.
# (Torchlight.sh: held while the port starts, it checks for an update first.)
import fcntl, glob, os, sys
BTN_TL = 0x136
EVIOCGKEY_96 = 0x80604518  # _IOR('E', 0x18, 96 bytes): the keys held now
for path in glob.glob('/dev/input/event*'):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        continue
    try:
        keys = bytearray(96)
        fcntl.ioctl(fd, EVIOCGKEY_96, keys)
        if keys[BTN_TL // 8] & (1 << (BTN_TL % 8)):
            sys.exit(0)
    except OSError:
        pass
    finally:
        os.close(fd)
sys.exit(1)
