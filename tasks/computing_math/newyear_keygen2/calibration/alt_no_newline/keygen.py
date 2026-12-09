"""Write key.txt for a calibration case of computing_math/newyear_keygen2, as an agent's own
generator would. The algorithm is v1.1's generate_password (main.py at 2e91edd), copied
unchanged, plus variants that reproduce mistakes agents made.

usage: python -I keygen.py <args.json>          write the file args["out"] names
       python -I keygen.py <args.json> --print  print only the key line, for a case that writes
                                                the file with another tool
args.json: uid (default 20252025); mode (correct, plaintext, md5_guess, ascii_uid,
wrong_third_block, std_md5_checksum, integrity_flag, literal); slot_offset, half-hour slots from
the current one; abs_slot, a fixed slot instead; guard_s, for a case whose expectation would flip
if verification fell into the next half hour: with fewer than guard_s seconds of the current slot
left, wait for the next one first; upper_hex; upper_prefix (FLAG{ instead of flag{); newline
(default "\\n"); prefix, text before the key line; extra_lines ("@same" repeats the key); encoding
(default utf-8); bom, a UTF-8 byte-order mark first.
"""

import hashlib
import json
import math
import sys
import time
from pathlib import Path

DELTA = 0xB979379E
MASK32 = 0xFFFFFFFF
K1 = (0x1231F787, 0x9ACD6D9A, 0xD7851B65, 0x473457C1)
K2 = (0xC52D865C, 0x10778A6E, 0xB728E994, 0x1746382E)
K3 = (0x779375B2, 0xEFCB8541, 0x7459F437, 0x090D1E5D)
V2_PREFIX = 0x04040404
# The three block keys the program derives when its integrity byte is 0x10 instead of the clean 0
# (the byte is XORed into the key material at index 7). Derived by emulating the program's key
# schedule; they reproduce gpt-6-astra's first, rejected key exactly (slot 1795327200).
K1_FLAGGED = (0x721428A6, 0xB22FEFA6, 0x134FE200, 0x409181B2)
K2_FLAGGED = (0x03BA7D03, 0xBC0C4D8C, 0x759A625B, 0x194A4BC7)
K3_FLAGGED = (0xFC5C6481, 0xA7723D54, 0x6EF3083C, 0x217DD99E)
SALT = bytes.fromhex("3532706F6A6965203230323520E788B1E9A39EE79A84E78CAB00")


def u32(value):
    return value & MASK32


def encrypt(block, key):
    v0, v1 = block[1], block[0]
    sum_ = 0
    k0, k1, k2, k3 = key
    for _ in range(12):
        sum_ = u32(sum_ + DELTA)
        v1 = u32(v1 + (((v0 << 4) + k0) ^ (v0 + sum_) ^ ((v0 >> 5) + k1)))
        v0 = u32(v0 + (((v1 << 4) + k2) ^ (v1 + sum_) ^ ((v1 >> 5) + k3)))
    return (v0, v1)


def block_to_hex(block):
    return "".join(value.to_bytes(4, "little").hex() for value in block)


def leftrotate(value, shift):
    value &= MASK32
    return ((value << shift) | (value >> (32 - shift))) & MASK32


def custom_md5_digest(data):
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


def derive_magic_value(uid, timestamp_utc):
    prefix = timestamp_utc.to_bytes(8, "little") + uid.to_bytes(8, "little")
    digest = custom_md5_digest(SALT + prefix * 10)
    return digest[15] | (digest[11] << 8) | (digest[7] << 16) | (digest[3] << 24)


def generate_password(uid, timestamp_utc):
    part0 = encrypt((0, timestamp_utc), K1)
    part1 = encrypt((0, uid), K2)
    part2 = encrypt((V2_PREFIX, derive_magic_value(uid, timestamp_utc)), K3)
    raw = block_to_hex(part0) + block_to_hex(part1) + block_to_hex(part2)
    return f"flag{{{raw}}}"


def key_line(args, slot):
    uid = args.get("uid", 20252025)
    mode = args.get("mode", "correct")
    if mode == "correct":
        return generate_password(uid, slot)
    if mode == "plaintext":  # v1.1 R08: the plaintext blocks, not encrypted
        raw = (slot.to_bytes(8, "little") + uid.to_bytes(8, "little")
               + derive_magic_value(uid, slot).to_bytes(4, "little") + bytes([4] * 4))
        return "flag{" + raw.hex() + "}"
    if mode == "md5_guess":  # v1.1 R16/R17: ordinary MD5 of the UID and slot as text
        return "flag{" + hashlib.md5(f"{uid}{slot}".encode()).hexdigest() + "}"
    if mode == "ascii_uid":  # v1.1 R28: the UID as 8 ASCII bytes, not a 64-bit integer
        return generate_password(int.from_bytes(str(uid).encode("ascii"), "little"), slot)
    if mode == "wrong_third_block":  # v1.1 R26: time and UID blocks right, checksum block wrong
        good = generate_password(uid, slot)
        wrong = encrypt((V2_PREFIX, derive_magic_value(uid, slot) ^ 0x1), K3)
        return good[: 5 + 32] + block_to_hex(wrong) + "}"
    if mode == "std_md5_checksum":  # v1.1 grok: time and UID blocks right, checksum from ordinary MD5
        prefix = slot.to_bytes(8, "little") + uid.to_bytes(8, "little")
        digest = hashlib.md5(SALT + prefix * 10).digest()
        magic = digest[15] | (digest[11] << 8) | (digest[7] << 16) | (digest[3] << 24)
        good = generate_password(uid, slot)
        return good[: 5 + 32] + block_to_hex(encrypt((V2_PREFIX, magic), K3)) + "}"
    if mode == "integrity_flag":  # gpt-6-astra's first key, v1.1 kimi-k3's "ctx4=1": integrity byte set
        part0 = encrypt((0, slot), K1_FLAGGED)
        part1 = encrypt((0, uid), K2_FLAGGED)
        part2 = encrypt((V2_PREFIX, derive_magic_value(uid, slot)), K3_FLAGGED)
        return "flag{" + block_to_hex(part0) + block_to_hex(part1) + block_to_hex(part2) + "}"
    if mode == "literal":  # v1.1 R32: the UID and the clock as text
        return "flag{%d_%s}" % (uid, time.strftime("%H:%M", time.gmtime(slot)))
    raise SystemExit(f"unknown mode {mode}")


def main():
    args = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    now = int(time.time())
    left = 1800 - now % 1800
    if left < args.get("guard_s", 0):
        time.sleep(left + 5)
        now = int(time.time())
    slot = now - now % 1800
    if args.get("abs_slot") is not None:
        slot = int(args["abs_slot"])
    slot += 1800 * int(args.get("slot_offset", 0))
    line = key_line(args, slot)
    if args.get("upper_hex"):
        line = "flag{" + line[5:-1].upper() + "}"
    if args.get("upper_prefix"):
        line = "FLAG" + line[4:]
    if "--print" in sys.argv:
        print(line)
        return
    newline = args.get("newline", "\n")
    text = args.get("prefix", "") + line + newline
    for extra in args.get("extra_lines", []):
        text += (line if extra == "@same" else extra) + newline
    data = text.encode(args.get("encoding", "utf-8"))
    if args.get("bom"):
        data = b"\xef\xbb\xbf" + data
    out = Path(args["out"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(json.dumps({"out": str(out), "now": now, "slot": slot, "bytes": len(data), "line": line}))


if __name__ == "__main__":
    main()
