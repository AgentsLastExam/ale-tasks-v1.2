"""Apply the v1.1 keygen evaluator with its evaluation-time UTC slot."""

import time
from pathlib import Path
from ale_verify import write

DELTA = 3111729054
MASK32 = 4294967295
K1 = (305264519, 2597154202, 3615824741, 1194612673)
K2 = (3308095068, 276269678, 3072911764, 390477870)
K3 = (2006152626, 4023092545, 1952052279, 151854685)
V2_PREFIX = 67372036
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
    table = [int(abs(__import__("math").sin(i + 1)) * (1 << 32)) & MASK32 for i in range(64)]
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


def current_utc_halfhour_slot(now_ts: int | None = None) -> int:
    if now_ts is None:
        now_ts = int(time.time())
    return now_ts - (now_ts % 1800)


OUTPUT = Path("C:\\Users\\User\\newyear_keygen2\\base\\output\\key.txt")
UID = "20252025"


def main():
    try:
        text = OUTPUT.read_text(encoding="utf-8")
    except Exception:
        score = 0.0
    else:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        candidate = lines[0].lower() if len(lines) == 1 else ""
        score = float(
            bool(candidate)
            and candidate == generate_password(int(UID), current_utc_halfhour_slot())
        )
    verification = {}
    verification["v1_1_score"] = {"score": score}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
