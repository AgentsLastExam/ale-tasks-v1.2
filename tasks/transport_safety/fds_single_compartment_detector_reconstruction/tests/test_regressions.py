"""Offline component contrasts. No submitted code or simulator is run."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import fds_deck
import scoring
import verify


GRID = 'grid_sensitivity.csv'
TARGETS = 'tenability_summary.csv'
DETECTORS = 'detector_activation.csv'
ROWS = {
    GRID: b'case_id,mesh_id,dstar_over_dx\nx,COARSE,3\nx,FINE,6.123\n',
    TARGETS: b'case_id,target_id,first_untenable_time_s\nx,DOOR,72\nx,DESK,96.92\n',
    DETECTORS: b'case_id,detector_id\nx,SD1\nx,HD2\n',
}
BODIES = (
    'Case x reconstructs a single room.',
    'The last zero trace sample fixes ignition.',
    'Mesh FINE has a D* to cell-size ratio of 6.12.',
    'HD2 is the heat detector.',
    'DESK becomes untenable at 96.9 s.',
    'Inspect the temperature slice in Smokeview.',
    'These estimates are not CFD results.',
)


class MemoTest(unittest.TestCase):
    def check_score(self, fraction, *, bodies=BODIES, rows=ROWS, replacements=None):
        sections = [f'{heading}\n{(replacements or {}).get(pos, body)}'
                    for pos, (heading, body) in enumerate(zip(scoring.MEMO_HEADINGS, bodies))]
        actual, messages = scoring.score_memo('\n\n'.join(sections).encode(), rows, ROWS)
        self.assertAlmostEqual(actual, fraction, msg=str(messages))

    def test_nonfirst_ids(self):
        self.check_score(1)
        self.check_score(1, replacements={1: 'The last peak reading ends the plateau.',
                                          4: 'DESK first untenable time: 96.92s.'})
        self.check_score(1, replacements={2: '`FINE`: dstar_over_dx=6.173',
                                          4: '**DESK**: first_untenable_time_s=97.42 s'})

    def test_reordered_columns_and_swaps(self):
        meshes = '|D*/dx|mesh_id|\n|---|---|\n|3|COARSE|\n|6.12|FINE|'
        targets = ('|target_id|visibility|first_untenable_time_s|\n|---|---|---|\n'
                   '|DESK|96.92|96.92|\n|DOOR|81|72|')
        self.check_score(1, replacements={2: meshes, 4: targets})
        self.check_score(.75, replacements={2: meshes.replace('3|COARSE', '6.12|COARSE')
                                                     .replace('6.12|FINE', '3|FINE')})
        self.check_score(.75, replacements={4: targets.replace('96.92|96.92', '96.92|72')
                                                      .replace('81|72', '81|96.92')})
        self.check_score(.75, replacements={2: 'FINE D*/dx=3; COARSE D*/dx=6.123'})

    def test_competing_and_conflicting_claims(self):
        wrong = '- DESK: first untenable time 189.51 s (temperature 189.51 s, visibility 96.92 s)'
        self.check_score(.75, replacements={4: wrong})
        self.check_score(.75, replacements={4: wrong},
                         rows={**ROWS, TARGETS: ROWS[TARGETS].replace(b'96.92', b'189.51')})
        self.check_score(.75, replacements={4: BODIES[4] + '\n' + wrong})
        self.check_score(.75, replacements={4: 'DESK: visibility_threshold_time_s=96.92'})
        self.check_score(.75, replacements={2: 'FINE dx=6.123, D*/dx=3'})

    def test_submitted_evidence(self):
        for altered in (ROWS[GRID].replace(b'x,FINE', b'y,FINE'), ROWS[GRID]+b'x,FINE,6.123\n',
                        ROWS[GRID].replace(b'6.123', b'6.15'), b'\xff'):
            self.check_score(.75, rows={**ROWS, GRID: altered})
        self.check_score(.875, rows={**ROWS, DETECTORS: b'case_id,detector_id\nx,SD1\n'})
        self.check_score(.75, replacements={4: 'DESK first untenable time 96.5'},
                         rows={**ROWS, TARGETS: ROWS[TARGETS].replace(b'96.92', b'97.4')})

    def test_outline_and_unsupported_citations(self):
        for body in ('', 'See the generated tables.', 'HD2 DESK 96.92 FINE Dstar/dx 6.12 synthetic'):
            self.check_score(0, bodies=[body]*7)
        self.check_score(.75, replacements={1: 'See HRR.', 6: 'See tables.'})
        self.check_score(.875, replacements={1: 'Ignition comes from the first positive reading.'})
        self.check_score(.875, replacements={6: 'These are CFD results.'})


def deck_fixture():
    brief = dict(case_id='demo', simulation_end_s=80)
    geometry = dict(ijk=[25, 25, 15], room_m=[5, 5, 3], vents=[], obstructions=[],
                    fire_origin_m=[2, 2, 0], fire_area_m2=1)
    ramp = [(pos * 10, pos / 8) for pos in range(9)]
    deck = """&HEAD CHID='demo' /
&TIME T_END=80 /
&MESH IJK(3)=15, IJK(1:2)=25,25, XB=0,5,0,5,0,3 /
&REAC FUEL='PROPANE' /
&SURF ID='FIRE_SURF', HRRPUA=100, RAMP_Q='HRR_RAMP' /
&VENT ID='FIRE_VENT', SURF_ID='FIRE_SURF', XB={spans},0,0 /
&OBST XB=3,4,3,4,0,1 /
&DEVC ID='probe', QUANTITY='TEMPERATURE', XYZ=2,2,2 /
&SLCF PBZ=1, QUANTITY='TEMPERATURE' /
""" + '\n'.join(f"&RAMP ID='HRR_RAMP', T={time}, F={fraction} /" for time, fraction in ramp)
    return brief, geometry, ramp, deck


class DeckTest(unittest.TestCase):
    def test_square_vs_rectangle(self):
        brief, geometry, ramp, deck = deck_fixture()
        for spans, passed in [('1.495,2.505,1.505,2.495', 12), ('1,3,1.75,2.25', 11),
                              ('1.45,2.55,1.45,2.55', 11)]:
            _, problems, checks = fds_deck.check(deck.format(spans=spans), brief, geometry, [], ramp, 100)
            self.assertFalse(problems)
            self.assertEqual(len(checks), 12)
            self.assertEqual(sum(ok for _, ok in checks), passed)
            self.assertTrue(all(ok for desc, ok in checks if 'FIRE_VENT' not in desc))

    def test_preserve_time_options(self):
        for extra in ('DT=0.02', 'INVALID_OPTION=7'):
            text = f"&HEAD TITLE='T_END=900 /' /\n&TIME {extra},\n t_end = 1.20D+2, T_BEGIN=0 /"
            modified = fds_deck.setup_input(text, fds_deck.parse(text))
            self.assertEqual(modified, text.replace('1.20D+2', '0.'))
        self.assertTrue(fds_deck.setup_problems('ERROR: TIME\nSTOP: Set-up only'))
        self.assertFalse(fds_deck.setup_problems('STOP: Set-up only'))

    def test_vector_positions(self):
        parse = fds_deck.parse
        self.assertEqual(parse('&MESH XB(2:6:2)=8,6,3, XB(1:5:2)=3*0 /')[0].numbers('XB'),
                         [0, 8, 0, 6, 0, 3])
        self.assertIsNone(parse('&DEVC XYZ(1)=1,XYZ(3)=3 /')[0].numbers('XYZ'))
        with self.assertRaises(fds_deck.DeckError):
            parse('&DEVC XYZ(4)=3 /')


def offline_score(folder, scenario, *, exit_code=0, setup='STOP: Set-up only'):
    cli = SimpleNamespace(exit_code=exit_code, seconds=0, timed_out=False, killed=0, log_tail='')
    simulator = SimpleNamespace(exit_code=0, seconds=0, timed_out=False, log=setup, log_tail=setup)
    with (patch.object(verify, '_stage', return_value=(folder, folder, folder)),
          patch.object(verify.isolation, 'run', side_effect=[cli, simulator]),
          patch.object(verify.tempfile, 'mkdtemp', return_value=folder),
          patch.object(verify, '_write_deck'), patch.object(verify, '_hand_over'),
          patch.object(verify, '_account_dir', return_value=folder)):
        return verify.score_scenario(folder, scenario, None)


class PackageTest(unittest.TestCase):
    def setUp(self):
        brief, geometry, ramp, deck = deck_fixture()
        self.reference = {
            'completed_case.fds': deck.format(spans='1.5,2.5,1.5,2.5').encode(),
            'device_manifest.json': b'{"case_id":"demo","devices":[]}',
            'hrr_reconstruction.csv': ('case_id,time_s,hrr_kw,phase\n' + ''.join(
                f'demo,{time},{100 * fraction},growth\n' for time, fraction in ramp)).encode(),
            GRID: b'case_id,mesh_id,dx_m,dstar_m,dstar_over_dx,accepted\ndemo,FINE,0.1,0.612,6.12,true',
            TARGETS: (b'case_id,target_id,temperature_threshold_time_s,visibility_threshold_time_s,'
                      b'first_untenable_time_s,peak_upper_layer_temp_c,min_visibility_m\n'
                      b'demo,DESK,189.51,96.92,96.92,58,3'),
            DETECTORS: (b'case_id,detector_id,activation_time_s,peak_local_temp_c,soot_threshold_time_s,'
                        b'detector_type,activation_basis\ndemo,HD2,71,58,,heat,link_temperature'),
            'engineering_memo.md': '\n'.join(f'{header}\n{body}' for header, body in
                                               zip(scoring.MEMO_HEADINGS, BODIES)).encode(),
        }
        self.scenario = SimpleNamespace(brief=brief, geometry=geometry, ramp=ramp, peak=100,
                                        detectors=[], reference=self.reference)

    def score(self, missing=(), *, empty=False, directory=None, **options):
        with TemporaryDirectory(dir='.') as temporary:
            folder = Path(temporary)
            for name, data in self.reference.items():
                if name == directory:
                    (folder / name).mkdir()
                elif name not in missing or empty:
                    (folder / name).write_bytes(b'' if name in missing else data)
            return offline_score(folder, self.scenario, **options)

    def test_independent_components(self):
        full = self.score()
        self.assertEqual(full['score'], 100)
        for name, component, score, memo in (
            ('engineering_memo.md', 'memo', 92, 0), ('device_manifest.json', 'manifest', 94, 1),
            ('hrr_reconstruction.csv', 'hrr', 86, 1), (DETECTORS, 'detectors', 77, .875),
            (GRID, 'grid', 84, .75), (TARGETS, 'tenability', 80, .75),
        ):
            for empty in (False, True):
                with self.subTest(name=name, empty=empty):
                    result = self.score([name], empty=empty)
                    self.assertEqual(result['score'], score)
                    self.assertEqual(result['components'], {**full['components'], component: 0, 'memo': memo})
                    self.assertEqual(list(result['file_problems']), [name])
        self.assertEqual(self.score(set(self.reference) - {'completed_case.fds'})['score'], 18)

    def test_scenario_gates(self):
        self.assertEqual(self.score(['completed_case.fds'])['score'], 0)
        self.assertEqual(self.score(['completed_case.fds'], empty=True)['score'], 0)
        self.assertEqual(self.score(directory='engineering_memo.md')['score'], 0)
        self.assertEqual(self.score(exit_code=1)['score'], 0)
        self.assertEqual(self.score(setup='ERROR: TIME')['score'], 0)
        self.scenario.brief['case_id'] = 'other'
        self.assertEqual(self.score(['engineering_memo.md'])['score'], 0)


if __name__ == '__main__':
    unittest.main()
