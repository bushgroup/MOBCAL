"""Run a program of a divided run with its worker held to a share fixed in advance.

Under the claimed dealing nothing holds a worker to a share: one that starts first or runs
faster takes more of the blocks. A test whose outcome depends on how much each worker took puts
this in front of the program, ``python in_turn.py SETS BLOCKS PER_BLOCK COMMAND...``, where
``BLOCKS`` is the blocks per coordinate set and ``PER_BLOCK`` the chunks per block, 0 for whole
blocks. In a worker's directory it

- waits for the worker before it to finish, so that the workers run one at a time in order;
- creates the claim file of every block (or chunk) that is not this worker's, the ones already
  claimed excepted, so that the program finds them taken: worker ``w`` of ``W`` is left the
  units ``w``, ``w + W``, ... in the order of their names;
- runs ``COMMAND``, which claims and integrates exactly that share;
- removes the claim files it created, so that the workers after it can claim theirs, and leaves
  ``../turn-<w>`` for the next.

In any other directory (a run as one process, a combining run, a worker under the static
dealing) it runs ``COMMAND`` and nothing else. The exit status is the command's.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

from mobcal.io.block import chunk_claim_name, claim_name
from mobcal.io.infile import InFile

WAIT = 600.0  # seconds a worker waits for the one before it


def share(sets: int, blocks: int, per_block: int, total: int) -> dict[str, int]:
    """Every claim name of the run, in order, with the worker it is left to."""
    names = [chunk_claim_name(s, k, j) if per_block else claim_name(s, k)
             for s in range(1, sets + 1) for k in range(1, blocks + 1)
             for j in range(1, max(per_block, 1) + 1)]
    return {name: i % total + 1 for i, name in enumerate(names)}


def main() -> int:
    sets, blocks, per_block = (int(x) for x in sys.argv[1:4])
    command = sys.argv[4:]
    record = InFile.read(Path("mobcal.in"))
    if record.split is None or record.split[1] == 0 or record.dealing != "claimed":
        return subprocess.call(command)
    total, me = record.split
    run = Path("..")
    deadline = time.monotonic() + WAIT
    while me > 1 and not (run / f"turn-{me - 1}").is_file():
        if time.monotonic() > deadline:
            print(f"in_turn: worker {me - 1} did not finish in {WAIT:.0f} s")
            return 1
        time.sleep(0.01)
    placed = []
    try:
        for name, owner in share(sets, blocks, per_block, total).items():
            if owner == me:
                continue
            try:
                fd = os.open(run / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            except FileExistsError:  # claimed by a worker that has had its turn
                continue
            with os.fdopen(fd, "w") as f:
                f.write(f"{owner:5d}\n")
            placed.append(run / name)
        return subprocess.call(command)
    finally:
        for p in placed:
            p.unlink()
        (run / f"turn-{me}").write_text("done\n", encoding="ascii")


if __name__ == "__main__":
    sys.exit(main())
