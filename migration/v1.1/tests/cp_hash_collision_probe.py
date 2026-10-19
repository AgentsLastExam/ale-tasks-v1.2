"""Exercise two deterministic v1.1 judge collisions without a full 50-seed run."""

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/computing_math/cp_test_gen_1"
manifest = json.loads((task / "image/asset-sources.json").read_text())
expected = {
    item["member"]: item["output_sha256"]
    for item in manifest["assets"]
    if item.get("member") in {"c.cpp", "e.cpp", "j.cpp"}
}
if set(expected) != {"c.cpp", "e.cpp", "j.cpp"}:
    raise ValueError("Missing checksum-pinned judge sources")


def input_case(length, ones, queries):
    if length > 200000 or len(queries) > 200000:
        raise ValueError("Test exceeds the original aggregate constraints")
    if any(not 1 <= left <= right <= length for left, right in queries):
        raise ValueError("Invalid query")
    bits = ["0"] * length
    for index in ones:
        if not 1 <= index <= length:
            raise ValueError("Invalid one position")
        bits[index - 1] = "1"
    rows = ["1", f"{length} {len(queries)}", "".join(bits)]
    rows.extend(f"{left} {right}" for left, right in queries)
    return ("\n".join(rows) + "\n").encode()


def main():
    sources = task / "verify/assets"
    for name, sha256 in expected.items():
        if hashlib.sha256((sources / name).read_bytes()).hexdigest() != sha256:
            raise ValueError(f"Judge source differs from the pinned archive: {name}")
    cases = {
        "c": input_case(
            150001,
            (index for index in range(1, 150002) if index not in {45272, 150001}),
            [(1, 150001), (4, 45272)],
        ),
        "e": input_case(131075, [1, 131073], [(1, 3), (131073, 131075)]),
    }
    with tempfile.TemporaryDirectory(prefix="cp-collision-") as directory:
        binaries = Path(directory)
        for name in ("c", "e", "j"):
            subprocess.run(
                [
                    "g++",
                    "-O2",
                    "-std=c++17",
                    str(sources / f"{name}.cpp"),
                    "-o",
                    str(binaries / name),
                ],
                check=True,
                capture_output=True,
                timeout=60,
            )
        for name, data in cases.items():
            reference = subprocess.check_output(
                [str(binaries / "j")], input=data, timeout=2
            ).strip()
            candidate = subprocess.check_output(
                [str(binaries / name)], input=data, timeout=2
            ).strip()
            if reference != b"2" or candidate != b"1":
                raise AssertionError(f"Unexpected {name} collision result")
            print(f"{name}: original reference=2, original submission=1")


if __name__ == "__main__":
    main()
