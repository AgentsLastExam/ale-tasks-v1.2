"""Score zdock_interface_scores.csv in a separate verifier (score_zdock_interface.py has the rules).

The reference is this verifier's own copy in assets/. The deliverable is opened relative to the
output directory with O_NOFOLLOW, checked to be a regular file before and after opening
(O_NONBLOCK, so a FIFO cannot block), and read with a size cap: a link, FIFO, directory or
oversized file scores 0 with the reason, like a missing file. Nothing the agent delivered is
executed or imported. Every failure of the table scores 0 with its reason; an unusable
reference is a verifier error, never a score.
"""

import os
import stat
import sys
from pathlib import Path

from orbit_verify import write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score_zdock_interface as scoring  # noqa: E402
OUTPUT = "/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base/output"
NAME = "zdock_interface_scores.csv"
MAX_BYTES = 8 * 1024 * 1024


class Unreadable(Exception):
    """The deliverable is not a readable regular file."""


def read_deliverable() -> bytes | None:
    """The file's bytes, None when it is absent, Unreadable when it is not a regular file."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        directory = os.open(OUTPUT, flags | os.O_DIRECTORY)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise Unreadable(f"output directory: {exc.strerror}") from exc
    try:
        try:
            before = os.stat(NAME, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(before.st_mode):
            raise Unreadable(f"{NAME} is not a regular file")
        if before.st_size > MAX_BYTES:
            raise Unreadable(f"{NAME} is larger than {MAX_BYTES} bytes")
        try:
            handle = os.open(NAME, flags | os.O_NONBLOCK, dir_fd=directory)
        except OSError as exc:
            raise Unreadable(f"{NAME} cannot be opened ({exc.strerror})") from exc
        try:
            after = os.fstat(handle)
            if not stat.S_ISREG(after.st_mode) or (after.st_dev, after.st_ino) != (before.st_dev, before.st_ino):
                raise Unreadable(f"{NAME} changed while it was opened")
            chunks, size = [], 0
            while chunk := os.read(handle, 1 << 20):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise Unreadable(f"{NAME} is larger than {MAX_BYTES} bytes")
                chunks.append(chunk)
            return b"".join(chunks)
        except OSError as exc:
            raise Unreadable(f"{NAME} cannot be read ({exc.strerror})") from exc
        finally:
            os.close(handle)
    finally:
        os.close(directory)


def verify() -> dict:
    reference = scoring.load_reference(
        (HERE / "assets" / "zdock_v4_reference_output.csv").read_text(encoding="utf-8")
    )
    try:
        payload = read_deliverable()
    except Unreadable as exc:
        return {"reward": 0.0, "passed": False, "failures": [str(exc)]}
    if payload is None:
        return {"reward": 0.0, "passed": False, "failures": [f"missing output: {OUTPUT}/{NAME}"]}
    return scoring.evaluate(payload, reference)


write(verify())
