"""Offline product regressions; no reducer or isolation launcher is executed."""

import csv
import io
import json
import math
import os
from pathlib import Path
import tempfile
import unittest

import numpy as np

import control
import score_outputs as scoring

ASSETS = Path(os.environ.get('ACS_TEST_ASSETS', Path(__file__).parent / 'assets'))
CATALOG, ALIGN = 'source_catalog.csv', 'alignment_solution.csv'
QC, REPORT, IMAGE = 'photometry_qc.json', 'reduction_report.md', 'drizzled_image.csv'


def products(folder):
    return {name: (folder / name).read_bytes() for name in scoring.REQUIRED_VISIT_FILES}


def reference(visit):
    folder = ASSETS / 'reference' / visit
    inputs = ASSETS / 'visits' / visit
    context = json.loads((inputs / 'calibration_reference/acs_reference_context.json').read_bytes())
    files = products(folder)
    ref = scoring.Reference.load(visit, files, context, (inputs / 'reference_catalogs/gaia_seed.csv').read_bytes(),
                                 (folder / 'image_lines.json').read_bytes())
    return files, ref


def table(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def photometry(row, flux, zeropoint):
    return dict(row, flux_e_s=flux, mag_ab=zeropoint - 2.5 * math.log10(flux))


class ProductTests(unittest.TestCase):
    def setUp(self):
        self.files, self.ref = reference('acs_visit_f814w_cosmos')
        self.catalog = scoring.parse_table(self.files[CATALOG])[1]
        self.align = scoring.parse_table(self.files[ALIGN])[1]
        self.qc = scoring.parse_json(self.files[QC])

    def score(self, replacements):
        return scoring.score_visit(self.files | replacements, self.ref)

    def test_product_independence(self):
        for name, expected in ((CATALOG, 41.5), (ALIGN, 89.5), (REPORT, 100), (QC, 90), (IMAGE, 94)):
            for value in (None, b''):
                self.assertEqual(self.score({name: value}).points, expected, name)
        self.assertEqual(scoring.score_visit({}, self.ref).points, 0)
        headers = {name: self.files[name].splitlines()[0] for name in (CATALOG, ALIGN)}
        self.assertEqual(scoring.score_visit(headers | {QC: b'{"num_sources":0}'}, self.ref).points, 0)

    def test_independent_columns(self):
        for field, value, lost in (('mag_ab', '', 8), ('mag_ab', 'nan', 8), ('ra_deg', '', 8),
                                   ('flux_e_s', '', 18), ('sharpness', 'inf', 5), ('source_id', 'same', 5),
                                   ('flags', '', 0)):
            score = self.score({CATALOG: table([row | {field: value} for row in self.catalog])})
            self.assertEqual(score.points, 106-lost, field)
            self.assertEqual(score.items['qc_astrometric_rms']['points'], 3)
        self.catalog[0]['mag_ab'] = float(self.catalog[0]['mag_ab']) + 0.04
        score = self.score({CATALOG: table(self.catalog)})
        self.assertEqual(score.items['magnitude']['inconsistent'], 1)
        self.assertTrue(105 < score.points < 106)

    def test_shifts(self):
        self.assertEqual(self.score({ALIGN: table(self.align[::-1])}).points, 106)
        for axis in ('dx_pix', 'dy_pix'):
            for index in (0, -1):
                for value in ('NaN', '-inf', ''):
                    rows = self.align.copy()
                    rows[index] = rows[index] | {axis: value}
                    for order in (rows, rows[::-1]):
                        self.assertEqual(self.score({ALIGN: table(order)}).items['alignment']['points'], 0)
        for rows in (self.align[:-1], self.align + self.align[:1]):
            self.assertEqual(self.score({ALIGN: table(rows)}).items['alignment']['points'], 0)
        for key, value in (('rms_pix', '-1'), ('matched_sources', '2.5'), ('matched_sources', '')):
            self.assertEqual(self.score({ALIGN: table([row | {key: value} for row in self.align])}).points, 101)

    def test_report(self):
        paraphrase = (b'Bias, dark and flat corrections were applied. Exposures were registered to Gaia and '
                      b'combined with square drops. The anchor residual scatter is in QC. Pixels flagged as '
                      b'particle hits were excluded. x_mosaic=x_detector-dx_pix.')
        self.assertEqual(self.score({REPORT: paraphrase}).points, 106)
        self.assertEqual(self.score({REPORT: b'calacs-style AstroDrizzle-style astrometric RMS cosmic ray'}).points, 100)
        wrong = paraphrase.replace(b'-dx_pix', b'+dx_pix')
        self.assertEqual(self.score({REPORT: wrong}).points, 94.5)
        reversed_shifts = [dict(row, dx_pix=-float(row['dx_pix']), dy_pix=-float(row['dy_pix'])) for row in self.align]
        self.assertEqual(self.score({REPORT: wrong, ALIGN: table(reversed_shifts)}).points, 106)
        for claim in (b' Astrometric RMS: 0.9 pix', b' pixfrac 1.0', b' Cosmic ray pixels masked: 0',
                      b' Hot pixels masked: 0', b' We skipped the flat correction.', b' We did not divide by the flat.',
                      b' We did not mask cosmic rays.', b' aperture radius = 3.5', b' num_sources=29',
                      b' background_median_e_s=1', b' bias_level_electrons=999', b' hot_pixels_masked=0',
                      b' bias 104 e-', b' dark current 0.018 e-/s', b' Photometry: 27 sources',
                      b' r = 3.5 px circular apertures'):
            self.assertEqual(self.score({REPORT: paraphrase + claim}).points, 104.5, claim)
        self.assertEqual(self.score({REPORT: wrong + b' y_mosaic=y_detector-dy_pix'}).points, 94.5)

    def test_report_evidence(self):
        unrelated = (b'Bias dark flat. Sky subtracted. DQ 4096. We removed the neighbours. '
                     b'Gaia shifts coadd. RMS nearest. x_mosaic=x_detector-dx_pix.')
        self.assertEqual(self.score({REPORT: unrelated}).items['report']['points'], 0)
        alternative = (b'Debias each frame. Remove dark current. Divide by flat. Interpolate flagged samples. '
                       b'Translate to Gaia and average the rates. Anchor RMS is in QC. x_mosaic=x_det-dx.')
        self.assertEqual(self.score({REPORT: alternative}).points, 106)
        measured = alternative.replace(b'Anchor RMS is in QC',
                                       b'Astrometric RMS against Gaia anchors matched within 1.0 output pixel is 0.02 pixel')
        self.assertEqual(self.score({REPORT: measured}).points, 106)
        self.assertEqual(self.score({REPORT: measured.replace(b'0.02', b'0.5')}).points, 104.5)
        wrong_qc = json.dumps(dict(self.qc, astrometric_rms_pix=1)).encode()
        self.assertFalse(self.score({REPORT: alternative, QC: wrong_qc}).items['report']['anchor_rms'])
        self.assertTrue(self.score({QC: wrong_qc}).items['report']['anchor_rms'])
        self.assertFalse(self.score({CATALOG: None}).items['report']['anchor_rms'])
        self.assertFalse(self.score({ALIGN: None}).items['report']['registration_coadd'])

    def test_qc_precision(self):
        for pixfrac, expected in ((float(np.float32(.8)), 106), (.8001, 102), (1, 102), ('nan', 102)):
            qc = dict(self.qc, pixfrac=pixfrac, final_scale_arcsec_per_pix=float(np.float32(.05)))
            self.assertEqual(self.score({QC: json.dumps(qc).encode()}).points, expected)

    def test_reliability(self):
        for extras, rounded in ((1, 1), (5, .99), (14, .99)):
            rows = self.catalog + [dict(self.catalog[0], source_id=f'extra{index}', x=1) for index in range(extras)]
            report = self.files[REPORT].replace(f'count: {len(self.catalog)}'.encode(), f'count: {len(rows)}'.encode())
            score = self.score({CATALOG: table(rows), QC: json.dumps(dict(self.qc, num_sources=len(rows))).encode(),
                                REPORT: report})
            self.assertEqual(score.items['detection']['unmatched_rows'], extras)
            self.assertEqual(round((212+score.points)/318, 2), rounded)

    def test_crowding(self):
        totals = dict(plain=[], pruned=[], both=[])
        for folder in sorted((ASSETS / 'reference').glob('acs_visit_*')):
            files, ref = reference(folder.name)
            rows = scoring.parse_table(files[CATALOG])[1]
            positions = np.array([[star['x'], star['y']] for star in ref.sources])
            distances = np.linalg.norm(positions[:, None] - positions[None, :], axis=2)
            np.fill_diagonal(distances, math.inf)
            companion = max(np.unravel_index(distances.argmin(), distances.shape))
            plain = [photometry(row, control.aperture_rate(ref.image-ref.background, *pos), ref.zeropoint)
                     for row, pos in zip(rows, positions)]
            self.assertEqual(scoring.score_visit(files, ref).points, 106)
            for name, sources in (('plain', plain), ('pruned', rows), ('both', plain)):
                sources = sources.copy()
                if name != 'plain':
                    sources.pop(companion)
                changed = scoring.score_visit(files | {CATALOG: table(sources)}, ref)
                loss = 52 - sum(changed.items[key]['points'] for key in
                                ('detection', 'centroids', 'flux', 'magnitude', 'sky_position'))
                totals[name].append(106-loss)
            sparse = scoring.score_visit(files | {CATALOG: table(rows[:4])}, ref)
            self.assertTrue(0 < sparse.items['centroids']['points'] < 5)
        rewards = {key: round(sum(values)/318, 2) for key, values in totals.items()}
        self.assertEqual(rewards, dict(pruned=.98, plain=.93, both=.92))


def control_files(rate, radius=3):
    stream = io.StringIO()
    np.savetxt(stream, rate + control.SKY, delimiter=',')
    rows = [dict(x=cx, y=cy, flux_e_s=control.aperture_rate(rate, cx, cy, radius)) for cx, cy, _ in control.STARS]
    shifts = [dict(exposure_id=f'{control.NAME}_j{index+1:02d}', dx_pix=dx, dy_pix=dy)
              for index, (dx, dy) in enumerate(control.SHIFTS)]
    report = (b'Bias and dark subtracted, divided by flat. Zero weight on flagged pixels. '
              b'Frames registered and coadded with pixfrac 0.8. x_mosaic=x_detector-dx_pix. Anchor RMS: 0 pix.')
    return {IMAGE: stream.getvalue().encode(), QC: b'{"background_median_e_s":1.6}', CATALOG: table(rows),
            REPORT: report, ALIGN: table(shifts)}


class ControlTests(unittest.TestCase):
    def test_registration_and_report(self):
        files = control_files(control.template(.8))
        rows = scoring.parse_table(files[ALIGN])[1]
        negative = table([dict(row, dx_pix=-float(row['dx_pix']), dy_pix=-float(row['dy_pix'])) for row in rows])
        opposite = files[REPORT].replace(b'-dx_pix', b'+dx_pix')
        self.assertTrue(all(control.assess(files | {ALIGN: negative, REPORT: opposite})[0].values()))
        zeros = table([dict(row, dx_pix=0, dy_pix=0) for row in rows])
        for change in ({ALIGN: zeros}, {REPORT: opposite}, {ALIGN: table(rows[:-1])}):
            checks, _ = control.assess(files | change)
            self.assertFalse(checks['alignment'])
            self.assertFalse(checks['report_registration_coadd'])
        checks, _ = control.assess(files | {REPORT: b'Reduction'})
        self.assertTrue(checks['alignment'])
        self.assertFalse(any(value for key, value in checks.items() if key.startswith('report_')))

    def test_drop_with_rounded_registration(self):
        for phase in ((.16, .16), (.2, .2), (.16, .20)):
            for width in (.8, 1.):
                files = control_files(control.template(width, phase=phase))
                rows = scoring.parse_table(files[ALIGN])[1]
                files[ALIGN] = table([dict(row, dx_pix=float(row['dx_pix']) + phase[0] - .18,
                                          dy_pix=float(row['dy_pix']) + phase[1] - .18) for row in rows])
                checks, _ = control.assess(files)
                self.assertTrue(checks['alignment'])
                self.assertEqual(checks['drop'], width == .8)
                self.assertEqual(checks['report_registration_coadd'], width == .8)
        self.assertFalse(control.assess(control_files(control.template(.6)))[0]['drop'])

    def test_input(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch) / control.NAME
            control.stage(root)
            with (root / 'visit_asn.csv').open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 3)
            for row, (raw, dq) in zip(rows, control.frames()):
                data = (root / row['flt_file']).read_bytes()
                self.assertNotIn(b'SHIFT', data[:2880])
                self.assertEqual(data[2880:2880+raw.size*8], raw.astype('>f8').tobytes())
                np.testing.assert_array_equal(np.loadtxt(root / row['dq_file'], delimiter=','), dq)

    def test_responses(self):
        for mode, failure in (('masked', None), ('bias_first', None), ('repair', None), ('variance', None),
                              ('unit', 'drop'), ('cosmic', 'cosmic'), ('hot', 'hot'), ('no_flat', 'calibration'),
                              ('visible_flat', 'calibration'), ('no_dark', 'calibration'), ('no_bias', 'calibration'),
                              ('nocal', 'calibration')):
            images, weights = [], []
            for raw, dq in control.frames():
                flat = 1 + .006*(control.XX-36) - .001*(control.YY-36)
                if mode == 'no_flat':
                    flat = 1
                elif mode == 'visible_flat':
                    flat = 1 + .00055*(control.XX-36) - .00035*(control.YY-36)
                bias = 0 if mode == 'no_bias' else 88
                dark = 0 if mode == 'no_dark' else .12
                rate = (raw/flat-bias)/550-dark
                if mode == 'nocal':
                    rate = raw/550
                if mode == 'bias_first':
                    rate = ((raw-bias)/550-dark)/flat
                if mode == 'repair':
                    for row, col in np.argwhere(dq != 0):
                        rate[row, col] = np.median(np.delete(rate[row-1:row+2, col-1:col+2], 4))
                    dq[:] = 0
                bits = {'hot': 4096, 'cosmic': 16}.get(mode, 4112)
                weight = (dq & bits) == 0
                images.append(rate)
                weights.append(weight * flat**2 if mode == 'variance' else weight)
            mosaic = control.genlib.drizzle(images, weights, control.SHIFTS, 1 if mode == 'unit' else .8)[0]
            checks, detail = control.assess(control_files(mosaic-control.SKY))
            if failure:
                self.assertFalse(checks[failure], mode)
                claim = {'hot': 'masking', 'cosmic': 'masking', 'drop': 'registration_coadd'}.get(failure, failure)
                self.assertFalse(checks['report_' + claim], mode)
                if mode in ('visible_flat', 'no_flat'):
                    self.assertTrue(scoring.near(float(np.median(detail['aperture_ratios'])), 1., .08))
                if mode in ('visible_flat', 'no_flat', 'nocal'):
                    self.assertFalse(checks['aperture'])
            else:
                self.assertTrue(all(checks.values()), (mode, checks, detail))

    def test_alternatives_and_deductions(self):
        offsets = np.arange(72)[:, None] - np.arange(72)[None, :] + .18
        kernel = np.exp(-.5*(offsets/(.8/2.3548))**2)
        kernel /= kernel.sum(axis=1)[:, None]
        gaussian = kernel @ control.genlib.rate_image(control.STARS, control.SIGMA, .18, .18) @ kernel.T
        self.assertTrue(all(control.assess(control_files(gaussian))[0].values()))
        for kernel in ('gaussian', 'integrated_gaussian'):
            for width in (0.8, 1.0):
                checks, _ = control.assess(control_files(control.template(width, kernel)))
                self.assertEqual(checks['drop'], width == 0.8)
                if width == .8:
                    self.assertTrue(checks['aperture'])
                    self.assertFalse(control.assess(control_files(control.template(width, kernel), 3.5))[0]['aperture'])
        rate = control.template(.8)
        for estimator in ('centres', 'encircled'):
            rows = []
            for cx, cy, total in control.STARS:
                if estimator == 'centres':
                    flux = rate[np.hypot(control.XX-cx, control.YY-cy) <= 3].sum()
                else:
                    flux = total * (1 - math.exp(-4.5 / control.SIGMA**2))
                rows.append(dict(x=cx, y=cy, flux_e_s=flux))
            self.assertTrue(control.assess(control_files(rate) | {CATALOG: table(rows)})[0]['aperture'])
        files, ref = reference('acs_visit_f606w_lockman')
        for case, expected in ((control_files(rate), 106), (control_files(rate, 3.5), 102.4),
                               (control_files(control.template(1.)), 103.75),
                               (control_files(rate) | {REPORT: b'Reduction'}, 105),
                               (control_files(rate) | {QC: b'{"background_median_e_s":0}'}, 105), ({}, 90.4)):
            score = scoring.score_visit(files, ref)
            control.qualify(score, control.assess(case)[0])
            self.assertAlmostEqual(score.points, expected)
            self.assertAlmostEqual(sum(item['points'] for item in score.items.values()), expected)


if __name__ == '__main__':
    unittest.main()
