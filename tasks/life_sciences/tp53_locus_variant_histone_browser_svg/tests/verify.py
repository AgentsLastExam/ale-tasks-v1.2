"""Score the delivered output/output.svg (rules in score_svg.py).

The verifier runs on its own, with the collected output.svg and its own copy of the input
BigWig (assets/) and a pinned call inventory. It parses and statically renders the SVG,
executing nothing from it.

The delivery is read only when lstat shows a regular file, then opened with O_NOFOLLOW and
O_NONBLOCK and checked again on the descriptor, so a link, directory or FIFO in its place is a
missing output (0), never a hang or a crash; over MAX_BYTES it scores 0 unread. A problem with
the delivery is a scored result with its reason; a problem with this verifier's BigWig (a wrong
checksum, an unexpected window) raises, so it is a verifier error and never a silent 0.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
import os
import stat
from pathlib import Path

import pyBigWig
from orbit_verify import write

import score_svg as S

OUTPUT = Path("/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base/output/output.svg")
BIGWIG = Path(__file__).resolve().parent / "assets" / "wgEncodeBroadHistoneK562H3k27acStdSig.bigWig"
BIGWIG_SHA256 = "e2aed09ed416610efdb377bea7e38db4dd2bf419374836b9c3cbba56c2991009"
WINDOW_INTERVALS = 440            # pyBigWig's stored items overlapping the window
MAX_BYTES = 64 * 1024 * 1024      # v1.1's largest output was 174 kB


def window_intervals() -> list[tuple[int, int, float]]:
    digest = hashlib.sha256()
    with open(BIGWIG, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 22), b""):
            digest.update(block)
    if digest.hexdigest() != BIGWIG_SHA256:
        raise RuntimeError(f"verifier asset {BIGWIG.name} has sha256 {digest.hexdigest()}")
    bigwig = pyBigWig.open(str(BIGWIG))
    try:
        intervals = bigwig.intervals(S.CHROM, *S.WINDOW0) or []
    finally:
        bigwig.close()
    if len(intervals) != WINDOW_INTERVALS:
        raise RuntimeError(f"the BigWig holds {len(intervals)} items in the window, not {WINDOW_INTERVALS}")
    return [(int(a), int(b), float(v)) for a, b, v in intervals]


def read_delivery() -> tuple[bytes | None, str]:
    try:
        info = os.lstat(OUTPUT)
    except FileNotFoundError:
        return None, "output.svg is missing"
    except OSError as exc:
        return None, f"output.svg cannot be inspected: {exc.strerror}"
    if not stat.S_ISREG(info.st_mode):
        return None, "output.svg is not a regular file (a link, directory or special file is not an output)"
    try:
        fd = os.open(OUTPUT, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        return None, f"output.svg cannot be opened: {exc.strerror}"
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            return None, "output.svg is not a regular file"
        if info.st_size > MAX_BYTES:
            return None, f"output.svg is {info.st_size} bytes, over the {MAX_BYTES}-byte limit"
        chunks, size = [], 0
        while size <= MAX_BYTES:
            chunk = os.read(fd, 1 << 20)
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        if size > MAX_BYTES:
            return None, f"output.svg grew past the {MAX_BYTES}-byte limit"
        return b"".join(chunks), ""
    finally:
        os.close(fd)


def main() -> None:
    @lru_cache(maxsize=16)
    def zoom(bins):
        with pyBigWig.open(str(BIGWIG)) as bigwig:
            return [value or 0.0 for value in bigwig.stats(S.CHROM, *S.WINDOW0, nBins=bins)]

    profile_for = S.Reference(window_intervals(), zoom)

    data, problem = read_delivery()
    if data is None:
        write({"reward": 0.0, "checks": {}, "notes": [problem]})
        return
    result = S.score_svg_bytes(data, profile_for)
    signal = dict(result.signal)
    write({
        "reward": min(1.0, max(0.0, result.score)),
        "checks": result.checks,
        "notes": result.notes,
        "signal": signal,
        "signal_rho": float(signal.get("worst_rho", 0.0)),
    })


if __name__ == "__main__":
    main()
