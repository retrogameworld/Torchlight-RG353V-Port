"""Apply the handheld performance and interaction changes after wqn.

Requires a full build-tl.sh (OGRE as well as the engine) on first use.
"""
from pathlib import Path
import subprocess
import sys


def apply(root):
    patch = Path(__file__).with_suffix(".patch").read_bytes().replace(b"\r\n", b"\n")
    cmd = ["patch", "-p1", "--batch", "--forward", "--fuzz=0", "--no-backup-if-mismatch"]
    # Check all preimages first, including files inside the OGRE submodule.
    subprocess.run(cmd + ["--dry-run"], cwd=root, input=patch, check=True)
    subprocess.run(cmd, cwd=root, input=patch, check=True)


if __name__ == "__main__":
    apply(Path(sys.argv[1]).resolve())
