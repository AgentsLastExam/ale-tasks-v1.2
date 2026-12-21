"""Shared pieces of the HST ACS/WFC visit generator, reference reducer and response check.

Forward model inferred from the v1.1 visible visit (acs_visit_f606w_lockman) by a joint fit of
all four exposures (data minus model 7.5-19.7 e- rms per exposure against 5.6 e- read noise):
  rate_j(x, y)  = sky + sum_k F_k * G(x - X_k - dx_j, y - Y_k - dy_j; sigma_j)   [e-/s]
  raw_j(x, y)   = flat(x, y) * (bias + t_j * (dark + rate_j)) + N(0, read_noise) [e-]
with G a point-sampled circular Gaussian (unit integral), X_k, Y_k 0-based positions in the
anchored mosaic frame (x_mosaic = x_detector - dx), sigma_j growing by 0.025 px per exposure,
read noise about 5.6 e- and no Poisson term. Cosmic rays add charge at single pixels and are
flagged 4096 in the DQ CSV; hot pixels (flag 16) carry no excess in v1.1.
"""
from __future__ import annotations
import math
from pathlib import Path
import numpy as np

N = 72

def write_flt(path, data, cards):
    """A single-HDU FITS file laid out as v1.1's FLT files are: mandatory keywords, then the cards,
    values right-justified in columns 11-30 without comments, float64 big-endian data."""
    def card(key, value):
        if isinstance(value, bool):
            text = "T" if value else "F"
        elif isinstance(value, str):
            text = f"'{value}'"
        else:
            text = repr(value)
        return f"{key:<8}= {text:>20}".ljust(80)
    head = [card("SIMPLE", True), card("BITPIX", -64), card("NAXIS", 2), card("NAXIS1", data.shape[1]), card("NAXIS2", data.shape[0])]
    head += [card(k, v) for k, v in cards] + ["END".ljust(80)]
    block = "".join(head).encode("ascii")
    block += b" " * (-len(block) % 2880)
    payload = np.ascontiguousarray(data, dtype=">f8").tobytes()
    payload += b"\0" * (-len(payload) % 2880)
    Path(path).write_bytes(block + payload)


def psf(xx, yy, x0, y0, s):
    return np.exp(-((xx - x0) ** 2 + (yy - y0) ** 2) / (2 * s * s)) / (2 * math.pi * s * s)

def rate_image(sources, sigma, dx, dy, sky=0.0, only=None):
    """Noiseless count rate in one exposure's detector frame (sources: iterable of (x, y, F))."""
    yy, xx = np.indices((N, N))
    m = np.full((N, N), float(sky))
    for k, (X, Y, F) in enumerate(sources):
        if only is not None and k != only:
            continue
        m += F * psf(xx, yy, X + dx, Y + dy, sigma)
    return m

def overlap(d, pixfrac=0.8):
    """O[i, j]: fraction of output pixel i covered by the drop of input pixel j, for a shift d
    (input pixel centre j lands at output coordinate j - d); square drops of side pixfrac."""
    h = pixfrac / 2.0
    off = np.arange(N)[:, None] - (np.arange(N)[None, :] - d)
    return np.maximum(0.0, np.minimum(0.5, h - off) - np.maximum(-0.5, -h - off))

def drizzle(images, weights, shifts, pixfrac=0.8):
    num = np.zeros((N, N)); den = np.zeros((N, N))
    for img, w, (dx, dy) in zip(images, weights, shifts):
        X, Y = overlap(dx, pixfrac), overlap(dy, pixfrac)
        num += Y @ (w * img) @ X.T
        den += Y @ w @ X.T
    return np.divide(num, den, out=np.zeros((N, N)), where=den > 0), den

def flat_eval(expr, xx, yy):
    import ast
    tree = ast.parse(expr, mode="eval")
    allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub, ast.Mult, ast.USub, ast.UAdd,
               ast.Constant, ast.Name, ast.Load)
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise ValueError(f"unexpected flat model {expr!r}")
    return eval(compile(tree, "<flat>", "eval"), {"__builtins__": {}}, {"x": xx, "y": yy})

def sky_coords(x, y, ctx):
    s = ctx["pixel_scale_arcsec"] / 3600.0
    ra = ctx["ra0_deg"] + (np.asarray(x) - 36.0) * s / math.cos(math.radians(ctx["dec0_deg"]))
    dec = ctx["dec0_deg"] + (np.asarray(y) - 36.0) * s
    return ra, dec

def pixel_coords(ra, dec, ctx):
    s = ctx["pixel_scale_arcsec"] / 3600.0
    x = 36.0 + (np.asarray(ra) - ctx["ra0_deg"]) * math.cos(math.radians(ctx["dec0_deg"])) / s
    y = 36.0 + (np.asarray(dec) - ctx["dec0_deg"]) / s
    return x, y

def aperture_flux(image, x, y, r=3.0):
    from photutils.aperture import CircularAperture
    flux, _ = CircularAperture(np.column_stack([x, y]), r=r).do_photometry(image, method="exact")
    return np.asarray(flux, float)
