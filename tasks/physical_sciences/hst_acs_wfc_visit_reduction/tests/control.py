"""Single-visit response check. Inputs only are staged; expectations stay in memory."""

import csv
import json
import math
from types import SimpleNamespace

import numpy as np

from generator import genlib
from score_outputs import (ParseError, catalog_anchor_rms, compare_shifts, match, near, number,
                           parse_image, parse_json, parse_table, report_checks, report_text, shift_direction)


NAME = "acs_visit_f606w_north"
CONTEXT = dict(pixel_scale_arcsec=0.05, ab_zeropoint=26.398, ra0_deg=172., dec0_deg=24.,
               bias_level_electrons=88., dark_current_electrons_per_s=0.12,
               flat_model="1 + 0.006*(x-36) - 0.001*(y-36)",
               dq_flags={"16": "hot pixel", "4096": "cosmic ray"})
SKY = 1.6
SIGMA = 1.55
TIME = 550
SHIFTS = [(-0.82, 0.18), (0.18, -0.82), (1.18, 1.18)]
STARS = [(10.1, 11.3, 4500), (35.4, 10.6, 3900), (61.2, 12.8, 7200),
         (12.3, 35.1, 5400), (37.8, 37.5, 6100), (60.4, 34.2, 4900),
         (11.7, 60.8, 6800), (33.2, 62.1, 5200), (61.6, 59.3, 5300)]
HOT = (35, 20)
CR = (12, 53)
UNSEEDED = (1, 5)
YY, XX = np.indices((72, 72))


def frames():
    rng = np.random.default_rng(611)
    flat = 1 + 0.006 * (XX - 36) - 0.001 * (YY - 36)
    for index, shift in enumerate(SHIFTS):
        rate = genlib.rate_image(STARS, SIGMA, *shift, sky=SKY)
        dq = np.zeros(rate.shape, int)
        dq[HOT] = 16
        if index == 0:
            dq[CR] = 4096
        rate[dq != 0] += 480
        raw = flat * (CONTEXT['bias_level_electrons'] + TIME * (CONTEXT['dark_current_electrons_per_s'] + rate))
        yield raw + rng.normal(0, 5, raw.shape), dq


def stage(root):
    for name in ("calibration_reference", "reference_catalogs", "exposures", "dq"):
        (root / name).mkdir(parents=True)
    (root / "calibration_reference/acs_reference_context.json").write_text(json.dumps(CONTEXT))
    (root / "README_VISIT.md").write_text(f"# {NAME}\nSynthetic ACS/WFC F606W association.\n")
    with (root / "reference_catalogs/gaia_seed.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["source_id", "ra_deg", "dec_deg", "g_mag"])
        for index, (cx, cy, flux) in enumerate(STARS):
            if index not in UNSEEDED:
                ra, dec = genlib.sky_coords(cx, cy, CONTEXT)
                writer.writerow([f"S{index+1:03d}", ra, dec, CONTEXT['ab_zeropoint'] - 2.5 * math.log10(flux) + 0.12])
    with (root / "visit_asn.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["exposure_id", "flt_file", "dq_file", "exptime_s", "nominal_shift_x_pix",
                         "nominal_shift_y_pix", "filter"])
        for index, (raw, dq) in enumerate(frames()):
            exposure = f"{NAME}_j{index+1:02d}"
            flt, flags = f"exposures/{exposure}_flt.fits", f"dq/{exposure}_dq.csv"
            genlib.write_flt(root / flt, raw, [("EXPTIME", TIME), ("FILTER", "F606W"),
                             ("RA0", CONTEXT["ra0_deg"]), ("DEC0", CONTEXT["dec0_deg"]), ("CCDGAIN", 2)])
            np.savetxt(root / flags, dq, fmt="%d", delimiter=",")
            dx, dy = SHIFTS[index]
            writer.writerow([exposure, flt, flags, TIME, round(dx, 1), round(dy, 1), "F606W"])


def template(width, kernel='square', phase=(0.18, 0.18)):
    rate = genlib.rate_image(STARS, SIGMA, 0.18, 0.18)
    if kernel == 'square':
        return genlib.drizzle([rate], [np.ones_like(rate)], [phase], width)[0]
    sigma = width / math.sqrt(8 * math.log(2))

    def response(shift):
        offsets = YY - XX + shift
        if kernel == 'gaussian':
            weights = np.exp(-0.5 * (offsets / sigma)**2)
        else:
            integral = np.vectorize(math.erf)
            weights = integral((offsets + 0.5) / (math.sqrt(2)*sigma)) - integral((offsets - 0.5) / (math.sqrt(2)*sigma))
        return weights / weights.sum(axis=1)[:, None]

    return response(phase[1]) @ rate @ response(phase[0]).T


def aperture_rate(image, cx, cy, radius=3.):
    samples = (np.arange(40) + 0.5) / 40 - 0.5
    offsets = np.arange(-4, 5)
    cols, rows = offsets + round(cx), offsets + round(cy)
    horizontal = (cols[:, None] + samples - cx) ** 2
    vertical = (rows[:, None] + samples - cy) ** 2
    area = (vertical[:, None, :, None] + horizontal[None, :, None, :] <= radius**2).mean(axis=(2, 3))
    return float(np.sum(area * image[np.ix_(rows, cols)]))


def assess(files):
    checks = dict(calibration=False, drop=False, cosmic=False, hot=False, background=False, aperture=False)
    detail = {}
    text = report_text(files.get('reduction_report.md'))
    shifts = {f'{NAME}_j{index+1:02d}': shift for index, shift in enumerate(SHIFTS)}
    phase = np.full(2, .18)
    supported = False
    try:
        _, rows = parse_table(files.get('alignment_solution.csv') or b'')
        error, supported, residuals = compare_shifts(rows, shifts, shift_direction(text))
        checks['alignment'] = error <= .08
        detail['max_shift_error_pix'] = error
        if checks['alignment']:
            phase += np.mean(residuals, axis=0)
    except ParseError as exc:
        checks['alignment'] = False
        detail['alignment_error'] = str(exc)
    expected = template(0.8)
    try:
        image = parse_image(files.get("drizzled_image.csv") or b"")
    except ParseError as exc:
        image = None
        detail['image_error'] = str(exc)
    if image is not None:
        blank = (expected < 0.005) & (XX >= 3) & (XX <= 68) & (YY >= 3) & (YY <= 68)
        backgrounds = [float(np.median(image[blank & region])) for region in (XX < 20, XX > 52)]
        detail['sky_at_edges'] = backgrounds
        kernels = ('square', 'gaussian', 'integrated_gaussian')
        detail['drop_phase'] = phase.tolist()
        templates = [template(width, kernel, phase) for width in (0.8, 1.) for kernel in kernels]
        ratios, shape_errors = [], []
        for cx, cy, _ in STARS:
            core = np.hypot(XX - cx, YY - cy) < 5
            patch = image[core] - SKY
            ratios.append(float(patch.sum() / expected[core].sum()))
            shape_errors.append([float(np.linalg.norm(patch / max(1., patch.sum()) - model[core] / model[core].sum())
                                       / np.linalg.norm(model[core] / model[core].sum()))
                                 for model in templates])
        detail['star_rate_ratios'] = ratios
        checks['calibration'] = (all(near(bg, SKY, 0.08) for bg in backgrounds)
                                 and sum(near(ratio, 1., 0.08) for ratio in ratios) >= 8)
        correct, unit = np.median(shape_errors, axis=0).reshape(2, -1)
        detail.update(response_08=dict(zip(kernels, correct.tolist())), response_10=dict(zip(kernels, unit.tolist())))
        checks['drop'] = bool(correct.min() < 0.03 and not (unit.min() < 0.006 and unit.min() < correct.min()/2))
        for name, (row, col) in (("hot", HOT), ("cosmic", CR)):
            region = (abs(YY - row) <= 2) & (abs(XX - col) <= 2)
            peak = float(np.max(abs((image - SKY - expected)[region])))
            detail[name + '_peak_residual'] = peak
            checks[name] = peak < 20
    qc_rms, rms, count = None, None, 0
    try:
        qc = parse_json(files.get("photometry_qc.json") or b"")
        if not isinstance(qc, dict):
            raise ParseError('expected QC object')
        bg = number(qc.get('background_median_e_s'))
        qc_rms = number(qc.get('astrometric_rms_pix'))
        detail['reported_background'] = bg
        checks['background'] = near(bg, SKY, 0.05) and (image is None or near(bg, float(np.median(image)), 0.1))
    except ParseError as exc:
        detail['qc_error'] = str(exc)
    try:
        _, rows = parse_table(files.get("source_catalog.csv") or b"")
        count = len(rows)
        measured = [(number(row.get('x')), number(row.get('y')), number(row.get('flux_e_s'))) for row in rows]
        anchors = [star[:2] for index, star in enumerate(STARS) if index not in UNSEEDED]
        rms = catalog_anchor_rms(np.array([row[:2] for row in measured], float).reshape(-1, 2), anchors)
        measured = np.array([row for row in measured if None not in row]).reshape(-1, 3)
        ratios = [float(measured[index, 2] / aperture_rate(expected, *STARS[star][:2]))
                  for index, star, _ in match(measured[:, :2], np.array(STARS)[:, :2])]
        detail['aperture_ratios'] = ratios
        detail['aperture_in_range'] = sum(near(ratio, 1., .08) for ratio in ratios)
        checks['aperture'] = detail['aperture_in_range'] >= 5
    except ParseError as exc:
        detail['catalog_error'] = str(exc)
    facts = SimpleNamespace(cr=1, hot=len(SHIFTS), background=SKY, pixel_scale=CONTEXT['pixel_scale_arcsec'],
                            bias=CONTEXT['bias_level_electrons'], dark=CONTEXT['dark_current_electrons_per_s'])
    descriptions = report_checks(text, supported, facts, rms, qc_rms, count)
    detail.update(report_claims=descriptions, catalog_anchor_rms=rms)
    checks['report_calibration'] = descriptions['calibration'] and checks['calibration']
    checks['report_registration_coadd'] = descriptions['registration_coadd'] and checks['alignment'] and checks['drop']
    checks['report_masking'] = descriptions['masking'] and checks['hot'] and checks['cosmic']
    checks['report_anchor_rms'] = descriptions['anchor_rms']
    return checks, detail


def qualify(score, checks):
    shares = {"image": {"calibration": 3/12, "drop": 2/12},
              "qc_cosmic_rays": {"cosmic": 2/3}, "qc_hot_pixels": {"hot": 2/3},
              "qc_declared": {"background": 1/4}, "flux": {"aperture": 0.2}, "magnitude": {"aperture": 0.2},
              "alignment": {"alignment": 0.1}}
    report = score.items['report']
    unsupported = [claim for claim in ('calibration', 'registration_coadd', 'masking', 'anchor_rms')
                   if report[claim] and not checks['report_' + claim]]
    if unsupported:
        report['unsupported_on_control'] = unsupported
        report['control_deduction'] = .25 * len(unsupported)
        report['points'] -= report['control_deduction']
        score.points -= report['control_deduction']
    for item, requirements in shares.items():
        deduction = sum(share for name, share in requirements.items() if not checks[name])
        if deduction:
            value = score.items[item]
            lost = value['points'] * deduction
            value['control_deduction'] = lost
            value['points'] -= lost
            score.points -= lost
