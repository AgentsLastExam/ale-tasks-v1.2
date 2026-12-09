"""Score key.txt as v1.1's evaluate() did, over the half-hour slots the instruction accepts.

The valid key is v1.1's generate_password(20252025, T) (main.py at 2e91edd, copied unchanged
below): three blocks of a 12-round TEA variant (delta 0xB979379E) holding the UTC slot T, the
UID as a 64-bit little-endian integer, and a checksum from an MD5 whose length field is the bit
length plus 2. As in v1.1, key.txt is decoded as UTF-8, each line is stripped, blank lines are
dropped, exactly one line must remain, and it is compared lowercased. Changes:

- Slots. v1.1 accepted only the slot current at evaluation, so a correct key scored 0 once
  evaluation ran in a later half hour: two v1.1 runs wrote keys the program itself accepted and
  were evaluated 5 h later. T may now be any multiple of 1800 from 11 slots before the slot
  current at evaluation to 1 slot after it. 11 = ceil((18000 + 1800) / 1800): the agent's
  18000 s, plus one slot for the time between the agent's end and evaluation, so a key written at
  the very start of a session that used all its time still counts. The one later slot admits a
  solver clock slightly ahead of this verifier's; both are VMs that boot from the Host's clock,
  and the image build checks it within 60 s. A key 2 or more slots ahead, or 12 or more behind,
  such as the one in v1.1's public logs (slot 1788064200), scores 0.
- One leading U+FEFF is removed first: Windows PowerShell 5.1 writes it with -Encoding UTF8, and
  v1.1 kept it in the compared line.
- A missing, unreadable or non-UTF-8 key.txt (UTF-16, for instance) scores 0, as in v1.1.

Verification is separate: a fresh VM of the Task's image receives only key.txt, so nothing the
agent changed on its machine takes part in scoring.
"""

import math
import time
from pathlib import Path

from orbit_verify import write

OUTPUT_FILE = Path(r"E:\agenthle\computing_math\newyear_keygen2\base\output\key.txt")
UID = 20252025
SLOT_SECONDS = 1800
SLOTS_BEFORE = 11  # ceil((18000 + 1800) / 1800)
SLOTS_AFTER = 1

# ---- v1.1's key generator (main.py at 2e91edd), unchanged ----
DELTA = 0xB979379E
MASK32 = 0xFFFFFFFF
K1 = (0x1231F787, 0x9ACD6D9A, 0xD7851B65, 0x473457C1)
K2 = (0xC52D865C, 0x10778A6E, 0xB728E994, 0x1746382E)
K3 = (0x779375B2, 0xEFCB8541, 0x7459F437, 0x090D1E5D)
V2_PREFIX = 0x04040404
SALT = bytes.fromhex("3532706F6A6965203230323520E788B1E9A39EE79A84E78CAB00")


def u32(value: int) -> int:
    return value & MASK32


def encrypt(block: tuple[int, int], key: tuple[int, int, int, int]) -> tuple[int, int]:
    v0, v1 = block[1], block[0]
    sum_ = 0
    k0, k1, k2, k3 = key
    for _ in range(12):
        sum_ = u32(sum_ + DELTA)
        v1 = u32(v1 + (((v0 << 4) + k0) ^ (v0 + sum_) ^ ((v0 >> 5) + k1)))
        v0 = u32(v0 + (((v1 << 4) + k2) ^ (v1 + sum_) ^ ((v1 >> 5) + k3)))
    return (v0, v1)


def block_to_hex(block: tuple[int, int]) -> str:
    return "".join(value.to_bytes(4, "little").hex() for value in block)


def leftrotate(value: int, shift: int) -> int:
    value &= MASK32
    return ((value << shift) | (value >> (32 - shift))) & MASK32


def custom_md5_digest(data: bytes) -> bytes:
    shifts = [7, 12, 17, 22] * 4 + [5, 9, 14, 20] * 4 + [4, 11, 16, 23] * 4 + [6, 10, 15, 21] * 4
    table = [int(abs(math.sin(i + 1)) * (1 << 32)) & MASK32 for i in range(64)]
    a0, b0, c0, d0 = 0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476
    msg = bytearray(data)
    bit_len = (8 * len(msg)) & 0xFFFFFFFFFFFFFFFF
    msg.append(0x80)
    while len(msg) % 64 != 56:
        msg.append(0)
    bit_len = (bit_len + 2) & 0xFFFFFFFFFFFFFFFF
    msg += bit_len.to_bytes(8, "little")
    for offset in range(0, len(msg), 64):
        chunk = msg[offset : offset + 64]
        words = [int.from_bytes(chunk[i : i + 4], "little") for i in range(0, 64, 4)]
        a, b, c, d = a0, b0, c0, d0
        for i in range(64):
            if i < 16:
                f = (b & c) | ((~b) & d)
                g = i
            elif i < 32:
                f = (d & b) | ((~d) & c)
                g = (5 * i + 1) % 16
            elif i < 48:
                f = b ^ c ^ d
                g = (3 * i + 5) % 16
            else:
                f = c ^ (b | (~d))
                g = (7 * i) % 16
            f = (f + a + table[i] + words[g]) & MASK32
            a, d, c, b = d, c, b, (b + leftrotate(f, shifts[i])) & MASK32
        a0 = (a0 + a) & MASK32
        b0 = (b0 + b) & MASK32
        c0 = (c0 + c) & MASK32
        d0 = (d0 + d) & MASK32
    return b"".join(value.to_bytes(4, "little") for value in (a0, b0, c0, d0))


def derive_magic_value(uid: int, timestamp_utc: int) -> int:
    prefix = timestamp_utc.to_bytes(8, "little") + uid.to_bytes(8, "little")
    digest = custom_md5_digest(SALT + prefix * 10)
    return digest[15] | (digest[11] << 8) | (digest[7] << 16) | (digest[3] << 24)


def generate_password(uid: int, timestamp_utc: int) -> str:
    part0 = encrypt((0, timestamp_utc), K1)
    part1 = encrypt((0, uid), K2)
    part2 = encrypt((V2_PREFIX, derive_magic_value(uid, timestamp_utc)), K3)
    raw = block_to_hex(part0) + block_to_hex(part1) + block_to_hex(part2)
    return f"flag{{{raw}}}"


# ---- scoring ----


def read_candidate() -> tuple[str | None, str | None, dict]:
    """The one key line, lowercased, or why there is none; and what the file held."""
    seen = {"bytes": None, "byte_order_mark": False, "line_count": 0}
    try:
        data = OUTPUT_FILE.read_bytes()
    except FileNotFoundError:
        return None, "key.txt is missing", seen
    except OSError as error:
        return None, f"key.txt cannot be read ({type(error).__name__})", seen
    seen["bytes"] = len(data)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None, "key.txt is not UTF-8", seen
    seen["byte_order_mark"] = text.startswith("\ufeff")
    text = text.removeprefix("\ufeff")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    seen["line_count"] = len(lines)
    if len(lines) != 1:
        return None, f"key.txt has {len(lines)} non-empty lines, not 1", seen
    return lines[0].lower(), None, seen


def verify() -> dict:
    candidate, problem, seen = read_candidate()
    now = int(time.time())
    slot = now - now % SLOT_SECONDS
    matched = None
    if candidate is not None:
        for offset in range(-SLOTS_BEFORE, SLOTS_AFTER + 1):
            if candidate == generate_password(UID, slot + offset * SLOT_SECONDS):
                matched = offset
                break
        if matched is None:
            problem = "the line is not the key for UID 20252025 in an accepted slot"
    return {
        "reward": 1.0 if matched is not None else 0.0,
        "uid": UID,
        **seen,
        "candidate": candidate[:200] if candidate is not None else None,
        "evaluation_slot_utc": slot,
        "accepted_slot_offsets": [-SLOTS_BEFORE, SLOTS_AFTER],
        "matched_slot_offset": matched,
        "problem": problem,
    }


if __name__ == "__main__":
    write(verify())
