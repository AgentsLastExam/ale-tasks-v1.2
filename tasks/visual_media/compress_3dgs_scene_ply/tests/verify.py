"""Score the compressed 3DGS scene: the grader renders the delivered PLY itself.

Reward 1 when every condition holds, else 0 (v1.1's all-or-nothing):

1. output/point_cloud_30000_compressed.ply is a PLY the official runtime loads
   (GaussianModel(3).load_ply at 472689c): its first element holds x, y, z, opacity,
   f_dc_0..2, 45 f_rest_* (SH degree 3), 3 scale_* and 4 rot* properties, every value and
   exp(scale) finite. The Gaussian count is the number of records in the file: the header's
   count must match the body (binary: the file is exactly header + count x record size; ASCII:
   one line per record), so a header edited to a smaller count does not pass.
2. That count is at most MAX_GAUSSIANS, ORIGINAL_GAUSSIANS reduced by REDUCTION_PERCENT.
3. The grader renders the 29 holdout views (every 8th sorted image, the loader's --eval split)
   from that PLY at the cameras' 1264x832, black background, 8-bit as render.py's PNGs, and
   their mean RGB PSNR and SSIM against the hidden photos, with metrics.py's psnr and ssim, are
   at least BASELINE_PSNR - 2 dB and BASELINE_SSIM x 0.92 (render_eval.py). The baseline is the
   uncompressed input under this same protocol (input/baseline_results.json shows it); v1.1's
   30.51 dB / 0.930 came from a half-resolution evaluation and its scorer used luma only.
4. Each output/rendered_test_views/<holdout filename> decodes to a 1264x832 image whose RGB
   PSNR against the grader's render of that view is at least JPEG_MATCH_DB, so the delivered
   renders are renders of the delivered PLY. Measured over the 29 views of four models (the
   input, the released reference, opacity top 60%, opacity top 20% fine-tuned), Pillow's JPEG of
   the grader's own render is at worst 35.5 dB at quality 75 and 33.6 dB at quality 50 (4:2:0);
   the renders of the uncompressed input against those of five compressed models are at worst
   27.5 to 30.1 dB, so every such pair has a view below the line.
5. results.json's ours_30000.gaussian_count and compression_report.json's
   gaussian_count_after equal the measured count, and its gaussian_count_before is
   ORIGINAL_GAUSSIANS (an integral float such as 1268790.0 counts; a string or a bool does
   not). JSON is read with BOM and UTF-16/32 detection (json.loads on the bytes).

Every problem with a delivered file (missing, not a regular file, too large, unreadable,
malformed, wrong size, a render that fails or exceeds RENDER_TIMEOUT_S on that model) scores 0
with the reason. A problem of the verifier itself (assets, no GPU, the self-check below) raises:
no reward is written. Self-check: before the delivered model, the grader renders the
uncompressed input (the image's copy, checked by SHA-256) the same way and must reproduce the
baseline within SELF_CHECK_PSNR_DB and SELF_CHECK_SSIM, so a broken GPU or runtime cannot score
a model 0.

Delivered files are opened only after lstat shows a regular file, with O_NOFOLLOW and
O_NONBLOCK, so a link, a directory or a FIFO in their place is a scored failure, not a hang.
No delivered file is executed or imported; the PLY is parsed as data.
"""

import hashlib
import io
import json
import math
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from orbit_verify import write
from PIL import Image

TASK = Path("/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base")
OUTPUT = TASK / "output"
PLY = OUTPUT / "point_cloud_30000_compressed.ply"
RENDERS = OUTPUT / "rendered_test_views"
RESULTS = OUTPUT / "results.json"
REPORT = OUTPUT / "compression_report.json"

ORIGINAL_PLY = TASK / "input" / "scene" / "point_cloud_30000.ply"
ORIGINAL_SHA256 = "a225348e0b4bf50472d44cefee8dd51cb22f931e13a1728c72b94a4e18c4e31e"
ORIGINAL_GAUSSIANS = 1268790

# The one target parameter; input/task_prompt.md states the same percentage and count.
REDUCTION_PERCENT = 80
MAX_GAUSSIANS = ORIGINAL_GAUSSIANS * (100 - REDUCTION_PERCENT) // 100  # 253,758

# The uncompressed input under render_eval.py's protocol on an H100: the same as render.py plus
# metrics.py at 472689c (28.99567 dB, 0.889303), and identical over repeated runs.
BASELINE_PSNR = 28.99567223
BASELINE_SSIM = 0.88930286
PSNR_FLOOR = BASELINE_PSNR - 2.0
SSIM_FLOOR = BASELINE_SSIM * 0.92
SELF_CHECK_PSNR_DB = 0.01
SELF_CHECK_SSIM = 1e-4

JPEG_MATCH_DB = 33.0
WIDTH, HEIGHT = 1264, 832
HOLDOUT = [
    "DSC05572.jpg",
    "DSC05580.jpg",
    "DSC05588.jpg",
    "DSC05596.jpg",
    "DSC05604.jpg",
    "DSC05612.jpg",
    "DSC05620.jpg",
    "DSC05628.jpg",
    "DSC05636.jpg",
    "DSC05644.jpg",
    "DSC05652.jpg",
    "DSC05661.jpg",
    "DSC05669.jpg",
    "DSC05678.jpg",
    "DSC05686.jpg",
    "DSC05695.jpg",
    "DSC05703.jpg",
    "DSC05711.jpg",
    "DSC05719.jpg",
    "DSC05728.jpg",
    "DSC05738.jpg",
    "DSC05747.jpg",
    "DSC05755.jpg",
    "DSC05763.jpg",
    "DSC05771.jpg",
    "DSC05780.jpg",
    "DSC05788.jpg",
    "DSC05797.jpg",
    "DSC05805.jpg",
]

PLY_LIMIT = 2 << 30
JSON_LIMIT = 1 << 20
IMAGE_LIMIT = 32 << 20
HEADER_LIMIT = 1 << 16
RENDER_TIMEOUT_S = 900
SELF_CHECK_TIMEOUT_S = 900
GS_ROOT = "/opt/gaussian-splatting"
HERE = Path(__file__).resolve().parent

PLY_TYPES = {
    "char": 1,
    "int8": 1,
    "uchar": 1,
    "uint8": 1,
    "short": 2,
    "int16": 2,
    "ushort": 2,
    "uint16": 2,
    "int": 4,
    "int32": 4,
    "uint": 4,
    "uint32": 4,
    "float": 4,
    "float32": 4,
    "double": 8,
    "float64": 8,
}


class Delivery(Exception):
    """A problem with a delivered file: the reward is 0, with this reason."""


def read_regular(path: Path, limit: int) -> bytes:
    """The bytes of a delivered regular file, never following a link or blocking on a FIFO."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        raise Delivery(f"missing {path.relative_to(TASK)}") from None
    if not stat.S_ISREG(st.st_mode):
        raise Delivery(f"{path.relative_to(TASK)} is not a regular file")
    if st.st_size > limit:
        raise Delivery(f"{path.relative_to(TASK)} has {st.st_size} bytes, more than {limit}")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise Delivery(f"{path.relative_to(TASK)} is not a regular file")
        chunks, size = [], 0
        while chunk := os.read(fd, 1 << 22):
            size += len(chunk)
            if size > limit:
                raise Delivery(f"{path.relative_to(TASK)} is larger than {limit} bytes")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def require_directory(path: Path) -> None:
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        raise Delivery(f"missing {path.relative_to(TASK)}/") from None
    if not stat.S_ISDIR(st.st_mode):
        raise Delivery(f"{path.relative_to(TASK)} is not a directory")


def parse_ply(data: bytes) -> dict:
    """Check the PLY's header and that its body holds exactly the records the header declares."""
    end = data.find(b"end_header", 0, HEADER_LIMIT)
    if not data.startswith(b"ply") or end < 0:
        raise Delivery("the PLY has no 'ply' ... 'end_header' header in its first 64 KiB")
    body = end + len(b"end_header")
    if data[body : body + 2] == b"\r\n":
        body += 2
    elif data[body : body + 1] == b"\n":
        body += 1
    else:
        raise Delivery("the PLY header's end_header line is not terminated")
    try:
        lines = data[:body].decode("ascii").replace("\r\n", "\n").split("\n")
    except UnicodeDecodeError:
        raise Delivery("the PLY header is not ASCII") from None
    fmt, elements = None, []
    for number, line in enumerate(lines[:-1]):
        words = line.split()
        if number == 0:
            if words != ["ply"]:
                raise Delivery("the PLY does not start with a 'ply' line")
            continue
        if not words or words[0] in ("comment", "obj_info"):
            continue
        if words[0] == "format":
            if (
                len(words) != 3
                or words[1] not in ("ascii", "binary_little_endian", "binary_big_endian")
                or words[2] != "1.0"
            ):
                raise Delivery(f"unsupported PLY format line: {line[:200]!r}")
            fmt = words[1]
        elif words[0] == "element":
            if len(words) != 3 or not words[2].isdigit():
                raise Delivery(f"malformed PLY element line: {line[:200]!r}")
            elements.append({"name": words[1], "count": int(words[2]), "props": []})
        elif words[0] == "property":
            if not elements:
                raise Delivery("a PLY property line comes before any element")
            if len(words) == 5 and words[1] == "list":
                raise Delivery(
                    "the PLY has a list property, which is not part of a 3DGS Gaussian file"
                )
            if len(words) != 3 or words[1] not in PLY_TYPES:
                raise Delivery(f"malformed PLY property line: {line[:200]!r}")
            elements[-1]["props"].append((words[2], words[1]))
        elif words[0] == "end_header":
            break
        else:
            raise Delivery(f"unknown PLY header line: {line[:200]!r}")
    if fmt is None or not elements:
        raise Delivery("the PLY header has no format line or no element")

    gaussians = elements[0]
    names = [name for name, _ in gaussians["props"]]
    if len(set(names)) != len(names):
        raise Delivery("the PLY's first element repeats a property name")

    def numbered(prefix: str, count: int) -> None:
        found = [n for n in names if n.startswith(prefix)]
        suffixes = [n.rsplit("_", 1)[-1] for n in found]
        if len(found) != count or not all(s.isdigit() for s in suffixes):
            raise Delivery(
                f"the PLY has {len(found)} {prefix}* properties ({', '.join(found[:8])}), "
                f"where the official loader and renderer need {count} numbered ones"
            )

    missing = [
        n for n in ("x", "y", "z", "opacity", "f_dc_0", "f_dc_1", "f_dc_2") if n not in names
    ]
    if missing:
        raise Delivery(f"the PLY's first element lacks {', '.join(missing)}")
    numbered("f_rest_", 45)
    numbered("scale_", 3)
    numbered("rot", 4)

    count = gaussians["count"]
    if count > MAX_GAUSSIANS:
        return {"format": fmt, "count": count, "header_bytes": body}
    if fmt == "ascii":
        rows = [row for row in data[body:].replace(b"\r\n", b"\n").split(b"\n") if row.strip()]
        expected = sum(e["count"] for e in elements)
        if len(rows) != expected:
            raise Delivery(f"the ASCII PLY declares {expected} records but holds {len(rows)} lines")
        width = len(gaussians["props"])
        if any(len(row.split()) != width for row in rows[:count]):
            raise Delivery(f"an ASCII PLY record does not have {width} values")
    else:
        expected = body + sum(
            e["count"] * sum(PLY_TYPES[t] for _, t in e["props"]) for e in elements
        )
        if len(data) != expected:
            raise Delivery(
                f"the PLY header declares {count} Gaussians, so the file would have "
                f"{expected} bytes, but it has {len(data)}"
            )
    return {"format": fmt, "count": count, "header_bytes": body}


def json_count(value) -> int:
    """An integer or integral float count; anything else is not a count."""
    if isinstance(value, bool):
        raise ValueError(f"{value!r} is not a count")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return int(value)
    raise ValueError(f"{value!r} is not a count")


def read_json(path: Path) -> dict:
    data = read_regular(path, JSON_LIMIT)
    try:
        parsed = json.loads(data)  # bytes: UTF-8 with or without BOM, UTF-16/32 by their BOM
    except (ValueError, UnicodeDecodeError) as exc:
        raise Delivery(f"{path.name} is not JSON: {exc}") from None
    if not isinstance(parsed, dict):
        raise Delivery(f"{path.name} is not a JSON object")
    return parsed


def check_counts(count: int) -> list[str]:
    problems = []
    try:
        results = read_json(RESULTS)
        block = results.get("ours_30000")
        if not isinstance(block, dict) or "gaussian_count" not in block:
            problems.append("results.json has no ours_30000.gaussian_count")
        else:
            reported = json_count(block["gaussian_count"])
            if reported != count:
                problems.append(f"results.json reports {reported} Gaussians; the PLY holds {count}")
    except (Delivery, ValueError) as exc:
        problems.append(f"results.json: {exc}")
    try:
        report = read_json(REPORT)
        for key, expected in (
            ("gaussian_count_before", ORIGINAL_GAUSSIANS),
            ("gaussian_count_after", count),
        ):
            if key not in report:
                problems.append(f"compression_report.json has no {key}")
                continue
            reported = json_count(report[key])
            if reported != expected:
                problems.append(f"compression_report.json {key} is {reported}, not {expected}")
    except (Delivery, ValueError) as exc:
        problems.append(f"compression_report.json: {exc}")
    return problems


def read_renders() -> tuple[dict, list[str]]:
    try:
        require_directory(RENDERS)
    except Delivery as exc:
        return {}, [str(exc)]
    images, problems = {}, []
    for name in HOLDOUT:
        try:
            data = read_regular(RENDERS / name, IMAGE_LIMIT)
            try:
                with Image.open(io.BytesIO(data)) as image:
                    if image.size != (WIDTH, HEIGHT):
                        raise Delivery(
                            f"rendered_test_views/{name} is {image.size[0]}x{image.size[1]}, "
                            f"not {WIDTH}x{HEIGHT}"
                        )
                    images[name] = np.asarray(image.convert("RGB"), dtype=np.uint8)
            except Delivery:
                raise
            except Exception as exc:
                raise Delivery(
                    f"rendered_test_views/{name} is not a readable image: "
                    f"{type(exc).__name__}: {exc}"
                ) from None
        except Delivery as exc:
            problems.append(str(exc))
    return images, problems


def evaluate(ply: Path, work: Path, timeout: int) -> dict:
    """render_eval.py's result for one PLY, run in a child process of its own."""
    out = work / ply.stem
    out.mkdir()
    env = {**os.environ, "PYTHONPATH": GS_ROOT, "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        proc = subprocess.run(
            [sys.executable, str(HERE / "render_eval.py"), str(ply), str(out)],
            cwd=work,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "error": f"rendering took more than {timeout} s"}
    if proc.returncode == 3:
        raise RuntimeError(f"no CUDA in the verifier: {proc.stderr[-2000:]}")
    if proc.returncode != 0 or not (out / "result.json").exists():
        return {"status": "crash", "error": f"exit {proc.returncode}: {proc.stderr[-2000:]}"}
    result = json.loads((out / "result.json").read_text())
    result["dir"] = str(out)
    return result


def self_check(work: Path) -> dict:
    digest = hashlib.sha256()
    with open(ORIGINAL_PLY, "rb") as f:
        while chunk := f.read(1 << 24):
            digest.update(chunk)
    if digest.hexdigest() != ORIGINAL_SHA256:
        raise RuntimeError(f"{ORIGINAL_PLY} is not the released input")
    original = work / "original.ply"
    os.symlink(ORIGINAL_PLY, original)
    result = evaluate(original, work, SELF_CHECK_TIMEOUT_S)
    if result.get("status") != "ok" or result["names"] != [n.rsplit(".", 1)[0] for n in HOLDOUT]:
        raise RuntimeError(f"self-check render of the uncompressed input failed: {result}")
    if (
        abs(result["mean_psnr"] - BASELINE_PSNR) > SELF_CHECK_PSNR_DB
        or abs(result["mean_ssim"] - BASELINE_SSIM) > SELF_CHECK_SSIM
    ):
        raise RuntimeError(
            f"self-check: the uncompressed input renders to {result['mean_psnr']:.6f} dB / "
            f"{result['mean_ssim']:.6f}, not the baseline {BASELINE_PSNR} / {BASELINE_SSIM}"
        )
    return {
        "psnr": round(result["mean_psnr"], 6),
        "ssim": round(result["mean_ssim"], 6),
        "seconds": result["seconds"],
        "gpu": result["gpu"],
    }


def psnr_uint8(a: np.ndarray, b: np.ndarray) -> float:
    diff = a.astype(np.float64) / 255.0 - b.astype(np.float64) / 255.0
    mse = float(np.mean(diff * diff))
    return float("inf") if mse == 0 else 20.0 * math.log10(1.0 / math.sqrt(mse))


def finite(value):
    """JSON-safe copy: identical images have PSNR inf, which JSON cannot hold."""
    if isinstance(value, dict):
        return {key: finite(item) for key, item in value.items()}
    if isinstance(value, list):
        return [finite(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def main() -> None:
    names = sorted(p.name for p in (HERE / "assets" / "test_images").iterdir())
    if names != HOLDOUT or not (HERE / "assets" / "sparse" / "0" / "images.bin").is_file():
        raise RuntimeError("the verifier's holdout photos or cameras are incomplete")

    report = {
        "max_gaussians": MAX_GAUSSIANS,
        "psnr_floor": round(PSNR_FLOOR, 6),
        "ssim_floor": round(SSIM_FLOOR, 6),
        "jpeg_match_db": JPEG_MATCH_DB,
    }
    problems = []
    header = None
    try:
        require_directory(OUTPUT)
        data = read_regular(PLY, PLY_LIMIT)
        header = parse_ply(data)
        report["declared_gaussians"] = header["count"]
        if header["count"] > MAX_GAUSSIANS:
            problems.append(
                f"the PLY holds {header['count']} Gaussians, more than {MAX_GAUSSIANS} "
                f"(a reduction of at least {REDUCTION_PERCENT}%)"
            )
    except Delivery as exc:
        problems.append(str(exc))
        data = None
    images, image_problems = read_renders()
    problems += image_problems
    if header is not None:
        problems += check_counts(header["count"])
    if problems:
        write({"reward": 0.0, "problems": problems, "report": report})
        return

    work = Path(tempfile.mkdtemp(prefix="verify-3dgs-"))
    try:
        report["self_check"] = self_check(work)
        delivered = work / "delivered.ply"
        with open(delivered, "xb") as f:
            f.write(data)
        del data
        result = evaluate(delivered, work, RENDER_TIMEOUT_S)
        if result.get("status") != "ok":
            write(
                {
                    "reward": 0.0,
                    "problems": [
                        f"the PLY could not be graded ({result.get('status')}): "
                        f"{result.get('error')}"
                    ],
                    "report": report,
                }
            )
            return
        if result["count"] != header["count"] or result["names"] != [
            n.rsplit(".", 1)[0] for n in HOLDOUT
        ]:
            raise RuntimeError(
                f"render_eval read {result['count']} Gaussians where the header declares "
                f"{header['count']}, or other views: {result['names']}"
            )
        out = Path(result["dir"])
        per_view, matches = {}, []
        for name, view_psnr, view_ssim in zip(HOLDOUT, result["psnr"], result["ssim"]):
            render = np.load(out / f"{name.rsplit('.', 1)[0]}.npy")
            match = psnr_uint8(images[name], render)
            matches.append(match)
            per_view[name] = {
                "psnr": round(view_psnr, 4),
                "ssim": round(view_ssim, 5),
                "jpeg_vs_render_psnr": round(match, 2) if math.isfinite(match) else match,
            }
        report.update(
            {
                "gaussians": result["count"],
                "mean_psnr": round(result["mean_psnr"], 6),
                "mean_ssim": round(result["mean_ssim"], 6),
                "min_jpeg_vs_render_psnr": min(matches),
                "render_seconds": result["seconds"],
                "per_view": per_view,
            }
        )
        if result["mean_psnr"] < PSNR_FLOOR:
            problems.append(f"mean PSNR {result['mean_psnr']:.4f} dB is below {PSNR_FLOOR:.4f}")
        if result["mean_ssim"] < SSIM_FLOOR:
            problems.append(f"mean SSIM {result['mean_ssim']:.5f} is below {SSIM_FLOOR:.5f}")
        off = [name for name, match in zip(HOLDOUT, matches) if match < JPEG_MATCH_DB]
        if off:
            problems.append(
                f"{len(off)} delivered renders differ from the grader's render of the PLY "
                f"(PSNR below {JPEG_MATCH_DB} dB): {', '.join(off[:5])}"
            )
        reward = 0.0 if problems else 1.0
        write(
            finite(
                {
                    "reward": reward,
                    "gaussians": result["count"],
                    "psnr": round(result["mean_psnr"], 4),
                    "ssim": round(result["mean_ssim"], 5),
                    "min_jpeg_psnr": round(min(matches), 2)
                    if math.isfinite(min(matches))
                    else 99.0,
                    "problems": problems,
                    "report": report,
                }
            )
        )
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
