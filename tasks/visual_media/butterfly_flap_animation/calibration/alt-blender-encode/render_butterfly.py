"""Reference solution: cut the supplied butterfly into a body and two wings, flap the wings about the
body axis with a perspective Y-rotation (exactly 4 open -> closed -> open cycles), fly the butterfly
along a smooth wavy path across the frame on black, and encode 135 frames (4.5 s) of 1920x1080 at
30 fps as H.264.

usage: render_butterfly.py <butterfly.jpeg> <out> [--writer ffmpeg|pyav|imageio|png]
  ffmpeg (default) pipes raw frames to ffmpeg/libx264; pyav and imageio encode with those
  libraries; png writes <out>/frame_0000.png ... for another encoder (e.g. Blender's).
"""

import argparse
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np

W, H, FPS, N = 1920, 1080, 30, 135
FLAPS = 4
THETA_MAX = math.radians(78.0)  # wing rotation about the body axis at a closure
PERSP = 4.0                      # camera distance in wing lengths: the wing tip grows as it rises
SPRITE_W = 0.36                  # open wingspan as a fraction of the frame width
X0, X1 = 0.22, 0.78              # horizontal travel of the centre (fractions of W): 0.56 W
Y_AMP, Y_CYCLES = 0.18, 2.0      # vertical sine: 4 turning points
AXIS_X = 500.0                   # body axis of the 1000x755 artwork
PAD = 300


def layers(path: str):
    """Colour, alpha and the body / left wing / right wing masks of the artwork."""
    img = cv2.imread(path)
    b, g, r = (img[..., i].astype(np.float32) for i in range(3))
    orange = ((r - b) > 80).astype(np.uint8)
    n, lab, st, cen = cv2.connectedComponentsWithStats(orange, 8)
    # body: head and abdomen on the axis, and the two antennae (thin, starting at the top of the head)
    body_ids = [i for i in range(1, n) if st[i, 4] > 30 and (
        abs(cen[i][0] - AXIS_X) < 15 or (100 < st[i, 1] < 115 and st[i, 4] < 2500))]
    alpha = np.clip((255.0 - np.minimum(np.minimum(r, g), b)) / 200.0, 0, 1)
    alpha *= cv2.dilate(orange, np.ones((5, 5), np.uint8)) > 0   # drops the grey watermark
    body = cv2.dilate(np.isin(lab, body_ids).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    xs = np.arange(img.shape[1])[None, :].repeat(img.shape[0], 0)
    return img.astype(np.float32), alpha.astype(np.float32), body, (~body) & (xs < AXIS_X), (~body) & (xs >= AXIS_X)


def premultiplied(col, alpha, mask):
    h, w = mask.shape
    out = np.zeros((h + 2 * PAD, w + 2 * PAD, 4), np.float32)
    a = alpha * mask
    out[PAD:PAD + h, PAD:PAD + w, :3] = col * a[..., None]
    out[PAD:PAD + h, PAD:PAD + w, 3] = a
    return out


def wing(layer, mask, theta, side):
    """Rotate one wing about the body axis by theta, with perspective (homography of its box)."""
    ys, xs = np.nonzero(mask)
    y0, y1 = ys.min(), ys.max()
    xo = xs.min() if side < 0 else xs.max()
    dx = abs(AXIS_X - xo)
    pz = PERSP * dx / (PERSP * dx - dx * math.sin(theta))
    yc = (y0 + y1) / 2
    src = np.float32([[AXIS_X, y0], [AXIS_X, y1], [xo, y0], [xo, y1]]) + PAD
    xo2 = AXIS_X + side * dx * math.cos(theta) * pz
    dst = np.float32([[AXIS_X, y0], [AXIS_X, y1], [xo2, yc + (y0 - yc) * pz], [xo2, yc + (y1 - yc) * pz]]) + PAD
    M = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(layer, M, (layer.shape[1], layer.shape[0]), flags=cv2.INTER_LINEAR)


def frames(path: str):
    col, alpha, body, left, right = layers(path)
    body_l, left_l, right_l = (premultiplied(col, alpha, m) for m in (body, left, right))
    scale = SPRITE_W * W / 1000.0
    for i in range(N):
        t = i / (N - 1)
        theta = THETA_MAX * (1 - math.cos(2 * math.pi * FLAPS * t)) / 2   # open at both ends
        wings = wing(left_l, left, theta, -1) + wing(right_l, right, theta, 1)
        sprite = body_l + wings * (1 - body_l[..., 3:4])
        x = W * (X0 + (X1 - X0) * (0.5 - 0.5 * math.cos(math.pi * t)))
        y = H * (0.5 + Y_AMP * math.sin(2 * math.pi * Y_CYCLES * t))
        M = np.float32([[scale, 0, x - scale * (PAD + AXIS_X)], [0, scale, y - scale * (PAD + 377.5)]])
        warped = cv2.warpAffine(sprite, M, (W, H), flags=cv2.INTER_LINEAR)
        yield np.clip(warped[..., :3], 0, 255).astype(np.uint8)   # premultiplied over black


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("out")
    ap.add_argument("--writer", default="ffmpeg", choices=["ffmpeg", "pyav", "imageio", "png"])
    args = ap.parse_args()
    out = Path(args.out)
    if args.writer == "png":
        out.mkdir(parents=True, exist_ok=True)
        for i, f in enumerate(frames(args.source)):
            cv2.imwrite(str(out / f"frame_{i:04d}.png"), f)
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    if args.writer == "ffmpeg":
        proc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                                 "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                                 "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                                 "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
        for f in frames(args.source):
            proc.stdin.write(f.tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise SystemExit("ffmpeg failed")
    elif args.writer == "pyav":
        import av
        with av.open(str(out), "w") as container:
            stream = container.add_stream("libx264", rate=FPS)
            stream.width, stream.height, stream.pix_fmt = W, H, "yuv420p"
            stream.options = {"crf": "18"}
            for f in frames(args.source):
                for packet in stream.encode(av.VideoFrame.from_ndarray(f, format="bgr24")):
                    container.mux(packet)
            for packet in stream.encode():
                container.mux(packet)
    else:
        import imageio.v2 as imageio
        with imageio.get_writer(str(out), fps=FPS, codec="libx264", quality=None,
                                ffmpeg_params=["-crf", "18"], pixelformat="yuv420p") as writer:
            for f in frames(args.source):
                writer.append_data(f[..., ::-1])


if __name__ == "__main__":
    main()
