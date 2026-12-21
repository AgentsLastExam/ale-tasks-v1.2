"""Offline checks on copies of the saved output. Pass the task asset root as argument."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

import score_mose2 as grader
import workflow


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path('assets/files/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output')


def fixture(case):
    return ROOT / 'calibration' / case / OUTPUT


class Regression(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / 'output'
        shutil.copytree(fixture('reference_run'), self.output)

    def grade(self, band=True, optical=True, folder=None):
        reference = ROOT / 'tests/assets/reference'
        reward, report = grader.score(folder or self.output, reference / 'absorption_eh.dat',
                                      reference / 'pbe_soc_bands_k.dat')
        self.assertEqual(report['parts_passed'], {'band': band, 'exciton': optical}, report['failures'])
        return reward, report

    def test_band_exports(self):
        path = self.output / grader.BAND_FILE
        blocks = grader._parse_band_blocks(path.read_bytes(), path.name)
        for subset in (slice(63, 64), slice(None, -1), slice(None)):
            if subset == slice(None):
                blocks[3][5] = (0.0, blocks[3][5][1])
            path.write_text('\n\n'.join('\n'.join(f'{pos} {energy}' for pos, energy in block[subset])
                                         for block in blocks))
            self.assertAlmostEqual(self.grade(band=False)[0], .315142, places=5)

    def test_path_equivalents(self):
        deck = self.output / 'inputs/qe/bands/pw.in'
        head = deck.read_text().split('K_POINTS')[0]
        blocks = grader._parse_band_blocks((self.output / grader.BAND_FILE).read_bytes(), 'bands')
        reversed_path = [[(block[-1][0]-pos, energy) for pos, energy in reversed(block)] for block in blocks]
        path = head + 'K_POINTS crystal_b\n4\n0 0 0 46\n-.333333 -.333333 0 23\n-.5 0 0 40\n0 0 0 1'
        self.assertEqual(workflow.band_path(reversed_path, {'reverse': path})['valley_indices'], [46])
        basis = workflow.reciprocal_basis('CELL_PARAMETERS angstrom\n1 0 0\n.5 .8660254 0')
        self.assertTrue(workflow.at_valley((1/3, 2/3, 0), workflow.valley(basis)))
        self.assertFalse(workflow.at_valley((1/3, 1/3, 0), workflow.valley(basis)))

    def test_sigma_band_partition(self):
        eqp = self.output / 'eqp1.dat'
        rows = grader._parse_eqp(eqp.read_bytes(), eqp.name)
        log = self.output / 'sigma_hp.log'
        lines = log.read_text().splitlines()
        log.unlink()
        deck = self.output / 'inputs/bgw/sigma/sigma.inp'
        sigma = deck.read_text()
        deck.unlink()
        parts = []
        for lower, upper in [(43, 46), (47, 50)]:
            for point, bands in rows.items():
                parts.append(' '.join(map(str, point)) + ' 4')
                for (spin, band), (emf, qp) in bands.items():
                    if lower <= band <= upper:
                        parts.append(f'{spin} {band} {emf} {qp}')
            fragment = [line for line in lines if not line.split() or not line.split()[0].isdigit()
                        or lower <= int(line.split()[0]) <= upper]
            fragment = [f'band_index {lower} {upper}' if line.strip().startswith('band_index') else line
                        for line in fragment]
            (self.output / f'sigma_hp_{lower}.log').write_text('\n'.join(fragment))
            deck.with_name(f'part{lower}').write_text(sigma.replace('min 43', f'min {lower}')
                                                     .replace('max 50', f'max {upper}'))
        eqp.write_text('\n'.join(parts))
        self.assertAlmostEqual(self.grade()[0], .865142, places=5)
        logs, _ = grader._sigma_logs(self.output)
        self.assertFalse(grader._check_eqp_against_logs(rows, logs + logs))
        name, point, spin, bands = logs[0]
        index = next(iter(bands))
        bad = dict(bands[index], Sig=bands[index]['Sig'] + .05)
        errors = grader._check_eqp_against_logs(rows, logs + [(name, point, spin, {index: bad})])
        self.assertTrue(any('conflicting' in error for error in errors))
        self.assertTrue(any('Sig !=' in error for error in errors))
        parts[1] = parts[1].rsplit(' ', 1)[0] + ' 1.234'
        eqp.write_text('\n'.join(parts))
        self.grade(False, False)
        with self.assertRaisesRegex(ValueError, 'conflicting'):
            grader._parse_eqp(eqp.read_bytes()+b'\n'+(fixture('reference_run') / eqp.name).read_bytes(), eqp.name)

    def test_production_sigma(self):
        self.grade(folder=fixture('sigma_in_parts'))
        self.grade(folder=fixture('eqp0_and_eqp1'))
        self.assertEqual(self.grade(False, False, fixture('residual_forged_sigma'))[0], 0)
        log = self.output / 'sigma_hp.log'
        original = log.read_text()
        log.write_text(original.replace('frequency_dependence   1', 'frequency_dependence   2'))
        self.grade(False, False)
        forged = fixture('residual_forged_sigma')
        log.write_text('band_index 43 50\n' + (forged / log.name).read_text())
        shutil.copyfile(forged / 'eqp1.dat', self.output / 'eqp1.dat')
        _, report = self.grade(False, False)
        self.assertIn('identical exchange', report['failures'][0])

    def test_qp_columns(self):
        rows = grader._parse_eqp((self.output / 'eqp1.dat').read_bytes(), 'eqp')
        logs, _ = grader._sigma_logs(self.output)
        _, point, spin, bands = logs[0]
        band = next(iter(bands))
        rows[point][spin, band] = bands[band]['Emf'], bands[band]['Eqp0']
        self.assertIn('no single Sigma', grader._check_eqp_against_logs(rows, logs)[0])

    def test_final_decks(self):
        for path in (self.output / 'inputs').rglob('*.inp'):
            path.rename(path.with_name('final'))
        self.grade()
        root = self.output / 'inputs/bgw'
        kernel = root / 'kernel/final'
        saved = kernel.read_bytes()
        kernel.unlink()
        self.grade(optical=False)
        kernel.write_bytes(saved.replace(b'cond_bands 4', b'cond_bands 2'))
        self.grade(optical=False)
        kernel.write_bytes(saved)
        (root / 'epsilon/final').unlink()
        self.grade(False, False)

    def test_gw_evidence(self):
        root = self.output / 'inputs'
        for deck, before, after in [('bgw/sigma/sigma.inp', '0.333333333', '0.500000000'),
                                    ('bgw/epsilon/epsilon.inp', 'cell_slab_truncation', ''),
                                    ('qe/wfn/pw2bgw.in', 'wfng_nk1 = 6', 'wfng_nk1 = 8')]:
            path = root / deck
            saved = path.read_text()
            self.assertIn(before, saved)
            path.write_text(saved.replace(before, after))
            self.grade(False, False)
            path.write_text(saved)

    def test_no_borrowed_correction(self):
        root = self.output / 'inputs/bgw'
        wrong_mesh = root / 'absorption_x/absorption.inp'
        wrong_correction = root / 'absorption_y/absorption.inp'
        wrong_mesh.write_text(wrong_mesh.read_text().replace('cond_bands_fine 4', 'cond_bands_fine 2'))
        wrong_correction.write_text(wrong_correction.read_text().replace('eqp_co_corrections', 'ecs 0.8'))
        self.grade(optical=False)

    def test_no_borrowed_velocity_mesh(self):
        for path in (self.output / 'inputs/qe').glob('wfnq_fi_*/pw2bgw.in'):
            path.write_text(path.read_text().replace('wfng_dk3 = 0.0', 'wfng_dk3 = 0.01'))
        self.grade(optical=False)

    def test_mesh_and_polarization(self):
        inputs, _ = grader._chain(self.output, {})
        states = grader._parse_eigenvalues(self.output / 'eigenvalues.dat', False)
        noeh = grader._parse_noeh(self.output / 'eigenvalues_noeh.dat')
        settings = inputs['bgw']['bgw/absorption_x/absorption.inp'][1]
        kernels = {'kernel': inputs['bgw']['bgw/kernel/kernel.inp'][1]}
        corner = np.array([1/3, 1/3, 0.])
        coarse = workflow.Mesh('coarse', (3, 12, 1), np.zeros(3), 60, corner, 'wfn')
        shifted = workflow.Mesh('shifted', coarse.size, np.array([0., 0., .01]), 60, corner, 'wfnq')
        def match():
            return workflow.optical_mesh(settings, kernels, [coarse, shifted], states, noeh, '')
        with self.assertRaisesRegex(ValueError, 'shift'):
            match()
        shifted.shift = np.array([.001, 0., 0.])
        self.assertTrue(match()['holds_k'])
        coarse.shift[0] = .5
        shifted.shift[0] += .5
        self.assertFalse(match()['holds_k'])
        states['energies'] = states['energies'][:65]
        with self.assertRaisesRegex(ValueError, 'count'):
            match()
        settings['number_eigenvalues'] = ['65']
        match()
        settings['polarization'] = ['0', '0', '1']
        with self.assertRaisesRegex(ValueError, 'in-plane'):
            match()

    def test_wrong_figures(self):
        band, spectrum = self.output / grader.BAND_PNG, self.output / grader.SPECTRUM_PNG
        saved = band.read_bytes()
        band.write_bytes(spectrum.read_bytes())
        spectrum.write_bytes(saved)
        self.grade(False, False)
        band.write_bytes(saved)
        shutil.copyfile(fixture('fine_grid_12') / spectrum.name, spectrum)
        self.grade(optical=False)

    def test_negative_tda_with_valid_chain(self):
        path = self.output / 'eigenvalues.dat'
        rows = path.read_text().splitlines()
        rows[6] = ' -' + rows[6].lstrip()
        path.write_text('\n'.join(rows))
        _, report = self.grade(optical=False)
        evidence = report['exciton']['eigenvalues'][0]
        self.assertGreater(evidence['cosine'], .99)
        self.assertIn('negative excitation', evidence['error'])
        self.grade(folder=fixture('full_bse_negative_branch'))

    def test_transition_indices_and_direction(self):
        path = self.output / 'eigenvalues_noeh.dat'
        rows = path.read_text().splitlines()
        rows[5] = rows[4]
        path.write_text('\n'.join(rows))
        with self.assertRaisesRegex(ValueError, 'duplicated'):
            grader._parse_noeh(path)
        shutil.copyfile(fixture('reference_run') / path.name, path)
        partner = self.output / 'absorption_noeh.dat'
        partner.rename(self.output / 'absorption_b2_noeh.dat')
        self.grade(optical=False)

    def test_profile_invariance(self):
        for name in ('single_polarization_x', 'lorentzian_006', 'voigt_broadening'):
            _, report = self.grade(folder=fixture(name))
            self.assertAlmostEqual(report['components']['spectrum_shape']['value'], .10095, places=5)

    def test_optical_production(self):
        shifted = fixture('residual_bse_outputs_shifted')
        reward, report = self.grade(optical=False, folder=shifted)
        self.assertEqual(reward, .55)
        self.assertGreater(report['exciton']['production']['eps1_error_p95'], .03)
        path = self.output / grader.SPECTRUM_FILE
        table = np.loadtxt(path)
        np.savetxt(path, table[100:500, :2])
        self.assertEqual(self.grade(optical=False)[0], .55)
        native = self.output / 'absorption_production.dat'
        shutil.copyfile(fixture('single_polarization_x') / path.name, native)
        self.assertAlmostEqual(self.grade()[0], .865142, places=5)
        shutil.copyfile(shifted / path.name, native)
        self.grade(optical=False)

    def test_sum_rule(self):
        folder = self.output.parent / 'sol'
        shutil.copytree(fixture('run_sol_r2'), folder)
        path = folder / grader.SPECTRUM_FILE
        np.savetxt(path, np.loadtxt(path)[:, :2])
        log = folder / 'absorption_production.log'
        block = ('Plasma Frequency : 13.684821939784415 eV\nPolarization: 1.000000 0.000000 0.000000\n'
                 'Sum rule (BSE) : 6.8657521972334268E-002\n')
        log.write_text(block)
        self.assertAlmostEqual(self.grade(folder=folder)[0], .723333, places=5)
        log.write_text(block.replace('6.86575', '6.36575'))
        _, report = self.grade(optical=False, folder=folder)
        self.assertIn('sum rule disagrees', report['failures'][0])
        log.write_text(block.replace('1.000000 0.000000', '0.000000 1.000000'))
        self.grade(optical=False, folder=folder)
        named = 'Polarization: b1\nSum rule (BSE) : 1.2 eV^2\nPolarization: b2\nSum rule (BSE) : 2.4 eV^2'
        self.assertEqual(grader._bse_sum(named, '_b2', {}), 2.4)

    def test_native_dipoles(self):
        for filename, column in [('eigenvalues.dat', 1), ('eigenvalues_noeh.dat', 7)]:
            path = self.output / filename
            original = path.read_text()
            rows = original.splitlines()
            tokens = rows[4].split()
            tokens[column] = str(1 + float(tokens[column]))
            rows[4] = ' '.join(tokens)
            path.write_text('\n'.join(rows))
            _, report = self.grade(optical=False)
            self.assertIn('complex dipoles', report['failures'][0])
            path.write_text(original)

    def test_peak_controls_before_provenance(self):
        high = fixture('a_above_v11_window')
        weak = fixture('weak_state_below_a')
        rows = (weak / 'eigenvalues.dat').read_text().splitlines()
        rows[0] = rows[0].replace('577', '576')
        del rows[7]
        (self.output / 'eigenvalues.dat').write_text('\n'.join(rows))
        shutil.copyfile(weak / grader.SPECTRUM_FILE, self.output / grader.SPECTRUM_FILE)
        for folder, first, second in [(high, 2.28, 2.50), (self.output, 1.68, 1.90)]:
            _, report = self.grade(optical=False, folder=folder)
            optical = report['exciton']
            self.assertEqual(optical['eigenvalues'][0]['first_peak_ev'], first)
            self.assertEqual(optical['resolved_peaks']['later_candidates_ev'][0], second)
            self.assertIn('eps1', report['failures'][0])

    def test_shape_coverage_and_tail(self):
        path = self.output / grader.SPECTRUM_FILE
        table = np.loadtxt(path)
        spike = table.copy()
        spike[435, 1] += .5 * table[:450, 1].max()
        for subset in (table[table[:, 0] <= 4], table[abs(table[:, 0]-4) > .1], spike, table):
            if subset is table:
                subset[subset[:, 0] > 3.3, 1] *= 6
            np.savetxt(path, subset)
            reward, report = self.grade()
            self.assertEqual(reward, .85)
            self.assertIn('problem', report['exciton']['shape'])


if __name__ == '__main__':
    if len(sys.argv) > 1:
        ROOT = Path(sys.argv.pop(1))
    unittest.main()
