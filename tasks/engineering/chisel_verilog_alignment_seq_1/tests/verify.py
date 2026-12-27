"""Score answer.json for engineering/chisel_verilog_alignment_seq_1 (separate verifier).

The deliverable is OUTPUT below, collected from the solver; the expected locations are
assets/answer.json: the union of the source-location comments on the two wires of DoubleBuffer
that equal stateReg == 2'h2 in firtool 1.138.0's unoptimized emission with values preserved,
{26:27, 30:22, 46:20, 59:51}. Previous option sweeps support this set but are not exhaustive.
An otherwise complete answer proving additional locations contradicts the key: flag it for
investigation rather than silently scoring it wrong or accepting a new reference.

Gates; failing any scores 0 with its reason:
- OUTPUT is a regular file (not a link, directory or FIFO; it is never followed) of at most
  1 MiB, UTF-8 with or without a byte-order mark, holding one JSON object with target_signal,
  target_location_in_optimized_sv, chisel_sources and evidence;
- target_signal is exactly "stateReg == 2'h2" and target_location_in_optimized_sv exactly
  "21.23-39" (v1.1 paid 0.1 for the first and never read the second);
- chisel_sources is a non-empty list whose every entry is "Fifo.scala:<line>:<col>" or the
  "src/main/scala/Fifo.scala:<line>:<col>" form firtool prints (normalised to the first);
- evidence is well formed (evidence.py: entries, whitelisted firtool options, names).
Then the score is 1 when the chisel_sources set equals the expected set, every evidence wire is
regenerated and proven equal to stateReg == 2'h2 of its own module on every reachable state, and
the union of the evidence wires' comment locations equals the chisel_sources set; else 0.
Other keys, order and duplicates are free. v1.1's 0.1 for the schema and 0.1 for the copied
target string are gates now: both are literals the instruction gives.
"""

import json
import os
import re
import stat
from pathlib import Path

import evidence

OUTPUT = Path("/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base/output/answer.json")
TARGET_SIGNAL = "stateReg == 2'h2"
TARGET_LOCATION = "21.23-39"
FIELDS = ("target_signal", "target_location_in_optimized_sv", "chisel_sources", "evidence")
MAX_BYTES = 1 << 20
ENTRY = re.compile(r"(?:src/main/scala/)?Fifo\.scala:([0-9]{1,9}):([0-9]{1,9})", re.ASCII)


def short(value, limit=200):
    """A JSON-safe echo of an agent value (no NaN, bounded length)."""
    try:
        text = value if isinstance(value, str) else repr(value)
    except RecursionError:
        text = f"<deeply nested {type(value).__name__}>"
    return text if len(text) <= limit else text[:limit] + "..."


def read_deliverable():
    """(bytes, None) or (None, reason)."""
    try:
        st = os.lstat(OUTPUT)
    except FileNotFoundError:
        return None, "answer.json missing"
    if not stat.S_ISREG(st.st_mode):
        return None, f"answer.json is not a regular file (mode {stat.filemode(st.st_mode)})"
    fd = os.open(OUTPUT, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            return None, "answer.json is not a regular file"
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return None, f"answer.json is larger than {MAX_BYTES} bytes"
    return data, None


def reject_constant(token):
    raise ValueError(f"{token} is not a JSON number")


def score(data, expected):
    """(reward, details) for the bytes of answer.json."""
    try:
        answer = json.loads(data.decode("utf-8-sig"), parse_constant=reject_constant)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        return 0, {"reason": f"answer.json is not valid UTF-8 JSON: {short(str(exc))}"}
    if not isinstance(answer, dict):
        return 0, {"reason": f"answer.json holds a {type(answer).__name__}, not an object"}
    missing = [k for k in FIELDS if k not in answer]
    if missing:
        return 0, {"reason": f"missing fields: {', '.join(missing)}"}
    if answer["target_signal"] != TARGET_SIGNAL:
        return 0, {"reason": f"target_signal is {short(answer['target_signal'])}, not {TARGET_SIGNAL!r}"}
    if answer["target_location_in_optimized_sv"] != TARGET_LOCATION:
        return 0, {"reason": "target_location_in_optimized_sv is "
                             f"{short(answer['target_location_in_optimized_sv'])}, not {TARGET_LOCATION!r}"}
    sources = answer["chisel_sources"]
    if not isinstance(sources, list) or not sources:
        return 0, {"reason": "chisel_sources is not a non-empty list"}
    found = set()
    for entry in sources:
        match = ENTRY.fullmatch(entry) if isinstance(entry, str) else None
        if not match:
            return 0, {"reason": f"chisel_sources entry {short(entry)} is not Fifo.scala:<line>:<col>"}
        found.add(f"Fifo.scala:{int(match.group(1))}:{int(match.group(2))}")
    try:
        evidence.check_entries(answer["evidence"])
    except evidence.EvidenceError as exc:
        return 0, {"reason": f"evidence: {exc}"}
    details = {"submitted": sorted(found)[:100],
               "missing": sorted(expected - found), "extra": sorted(found - expected)[:100]}
    if not expected <= found:
        return 0, {"reason": "location set differs from the expected set", **details}
    try:
        union, notes = evidence.check(answer["evidence"])
    except evidence.EvidenceError as exc:
        return 0, {"reason": f"evidence: {exc}", **details}
    details["evidence"] = notes
    if union != found:
        return 0, {"reason": "the evidence wires' comment locations "
                             f"{sorted(union)} are not the chisel_sources set", **details}
    if found != expected:
        raise RuntimeError(f"Proven locations outside the reference: {sorted(found - expected)}; {notes}")
    return 1, {"reason": "location set equals the expected set and the evidence proves it", **details}


def main():
    from orbit_verify import write

    expected = set(json.loads(Path("assets/answer.json").read_text())["chisel_sources"])
    data, reason = read_deliverable()
    reward, details = (0, {"reason": reason}) if data is None else score(data, expected)
    write({"reward": reward, **details})


if __name__ == "__main__":
    main()
