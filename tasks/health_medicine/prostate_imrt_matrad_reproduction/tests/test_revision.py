import copy
import csv
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Record

import numpy as np
from PIL import Image

import plot_judge
import score


def course():
    beams, refs = [], []
    for number, angle in enumerate(score.ANGLES, 1):
        first = Record(GantryAngle=angle, NominalBeamEnergy=6, IsocenterPosition=[1, 2, 3],
                       BeamLimitingDeviceAngle=0, PatientSupportAngle=0, CumulativeMetersetWeight=0,
                       BeamLimitingDevicePositionSequence=[Record(RTBeamLimitingDeviceType='MLCX',
                                                                  LeafJawPositions=[-2.5, 2.5])])
        beams.append(Record(BeamNumber=number, ControlPointSequence=[first, Record(CumulativeMetersetWeight=1)],
                            BeamLimitingDeviceSequence=[Record(RTBeamLimitingDeviceType='MLCX',
                                                               LeafPositionBoundaries=[-2.5, 2.5])]))
        refs.append(Record(ReferencedBeamNumber=number, BeamMeterset=20))
    group = Record(NumberOfFractionsPlanned=39, ReferencedBeamSequence=refs)
    return Record(FractionGroupSequence=[group], BeamSequence=beams)


class RevisionChecks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.ds = course()
        self.plan = score.read_plan(self.ds)
        self.replay = dict(nfx=39, w=np.ones(7), nr=np.ones(7, int), angles=score.ANGLES, rays=np.zeros((7, 3)))

    def fluence(self):
        return score.check_plan_fluence(self.plan, self.replay)

    def test_geometry_and_inheritance(self):
        for field, value in [('PatientSupportAngle', 5), ('BeamLimitingDeviceAngle', 90),
                             ('GantryAngle', 12), ('GantryRotationDirection', 'CW'),
                             ('NominalBeamEnergy', 10), ('IsocenterPosition', [4, 2, 3])]:
            altered = copy.deepcopy(self.ds)
            setattr(altered.BeamSequence[0].ControlPointSequence[1], field, value)
            with self.assertRaisesRegex(score.Reject, field):
                score.read_plan(altered)
        self.ds.BeamSequence[0].ControlPointSequence[1].GantryAngle = 360
        score.read_plan(self.ds)
        del self.ds.BeamSequence[0].ControlPointSequence[0].NominalBeamEnergy
        with self.assertRaisesRegex(score.Reject, 'first control point: missing NominalBeamEnergy'):
            score.read_plan(self.ds)

    def test_fraction_group(self):
        self.ds.FractionGroupSequence[0].NumberOfFractionsPlanned = 38
        with self.assertRaisesRegex(score.Reject, 'NumberOfFractionsPlanned'):
            score.read_plan(self.ds)
        self.replay['nfx'] = 38
        self.assertFalse(self.fluence()['ok'])

    def test_inconsistent_delivery(self):
        beam = self.ds.BeamSequence[0]
        beam.NumberOfControlPoints = 3
        with self.assertRaisesRegex(score.Reject, 'control point count'):
            score.read_plan(self.ds)
        beam.ControlPointSequence.append(Record(CumulativeMetersetWeight=0.5))
        with self.assertRaisesRegex(score.Reject, 'cumulative meterset'):
            score.read_plan(self.ds)

    def test_beamwise_shared_scale(self):
        self.assertAlmostEqual(self.fluence()['scale_w_per_meterset'], 0.05)
        self.plan['beams'][0]['meterset'] *= 1.019
        self.assertTrue(self.fluence()['ok'])
        self.plan['beams'][0]['meterset'] = 20 * 1.025
        result = self.fluence()
        self.assertFalse(result['ok'])
        self.assertGreater(result['rel_error'], 0.01)

    def test_off_ray_and_jaw_intersection(self):
        for _, state in self.plan['beams'][0]['states']:
            state['MLCX'] = np.array([-2.5, 7.5])
        self.assertFalse(self.fluence()['ok'])
        for _, state in self.plan['beams'][0]['states']:
            state['ASYMX'] = np.array([-2.5, 2.5])
        self.assertTrue(self.fluence()['ok'])
        for _, state in self.plan['beams'][0]['states']:
            state['MLCX'] = state['ASYMX'] = np.array([-2.5, 0])
        self.replay['w'][0] = 0.5
        self.assertTrue(self.fluence()['ok'])
        self.replay['w'][0] = 0.25
        self.assertFalse(self.fluence()['ok'])

    def test_end_encoding_not_endpoint_average(self):
        beam = self.plan['beams'][0]
        beam['states'][0][1]['MLCX'] = np.zeros(2)
        self.assertEqual(self.fluence()['reading'], 'end')
        self.replay['w'][0] = 0.5
        self.assertFalse(self.fluence()['ok'])

    def test_equivalent_fourteen_level_sequences(self):
        levels = np.arange(1, 15)
        self.replay['nr'][0] = len(levels)
        self.replay['w'] = np.r_[levels, np.ones(6)]
        self.replay['rays'] = np.zeros((len(levels) + 6, 3))
        self.replay['rays'][:len(levels), 0] = 5 * (levels - 1)
        beam = self.ds.BeamSequence[0]
        first = beam.ControlPointSequence[0]
        for nested in (True, False):
            points = []
            cumulative = 0
            for level in levels:
                left = 5 * (level - 1) - 2.5
                right = 5 * len(levels) - 2.5 if nested else left + 5
                point = copy.deepcopy(first)
                point.CumulativeMetersetWeight = cumulative
                point.BeamLimitingDevicePositionSequence[0].LeafJawPositions = [left, right]
                cumulative += 1 if nested else level
                points.extend((point, Record(CumulativeMetersetWeight=cumulative)))
            beam.ControlPointSequence = points
            self.ds.FractionGroupSequence[0].ReferencedBeamSequence[0].BeamMeterset = 20 * cumulative
            self.plan = score.read_plan(self.ds)
            self.assertTrue(score.check_segments(self.plan)['ok'])
            self.assertAlmostEqual(self.fluence()['rel_error'], 0)
        self.replay['w'][0] = 4
        self.assertFalse(self.fluence()['ok'])

    def test_segment_cap_independent_of_fluence(self):
        beam = self.plan['beams'][0]
        aperture = beam['states'][0][1]
        for count in (25, 26):
            beam['states'] = [(index / count, aperture) for index in range(count + 1)]
            self.assertTrue(self.fluence()['ok'])
            result = score.check_segments(self.plan)
            self.assertEqual(result['segments_per_beam'][0], count)
            self.assertEqual(result['ok'], count == 25)

    def test_closed_not_crossed_leaf_pair(self):
        beam = self.plan['beams'][0]
        beam['devices']['MLCX'] = np.array([-2.5, 2.5, 7.5])
        for _, state in beam['states']:
            state['MLCX'] = np.array([-2.5, 0., 2.5, 0.])
        self.assertTrue(self.fluence()['ok'])
        beam['states'][0][1]['MLCX'][1] = 1.
        with self.assertRaisesRegex(score.Reject, 'crossed opposing MLCX leaves'):
            self.fluence()

    def test_structures(self):
        body = np.array([True, False])
        self.assertEqual(score.body_extent(body, body, body), (1, 1))
        self.assertEqual(score.body_extent(np.ones(2, bool), body, body), (1, 0.5))
        target = dict(name='PTV', number=1, type='PTV', mask=body)
        alias = dict(target, name='PTV_7800', number=2)
        notes = []
        score.index_rois([target, alias], notes)
        self.assertFalse(notes)
        score.index_rois([alias, dict(target, mask=~body)], notes)
        self.assertIn('conflicting', notes.pop())
        score.index_rois([dict(target, type='ORGAN')], notes)
        self.assertIn('RTROIInterpretedType PTV', notes.pop())

    def test_inclusive_body_limit(self):
        operator, limit = score.NORMS['External_Dmax'][3:5]
        self.assertTrue(score.passes(83.96, operator, limit, score.CONSTRAINT_TOL))
        self.assertFalse(score.passes(83.961, operator, limit, score.CONSTRAINT_TOL))

    def test_unexpanded_target_copies(self):
        original = dict(name='PTV_placeholder', number=1, type='CTV', mask=np.array([True, False]))
        named = dict(original, name='CTV_Prostate_SV', number=2)
        notes = []
        indexed = score.index_rois([original, named], notes)
        self.assertIs(indexed['CTV'], original)
        self.assertFalse(notes)
        score.index_rois([original, dict(named, mask=~original['mask'])], notes)
        self.assertIn('conflicting ROIs for CTV', notes.pop())
        score.index_rois([dict(named, type='PTV')], notes)
        self.assertIn('RTROIInterpretedType CTV', notes.pop())

    def test_status_and_mu_alias(self):
        path = self.folder / 'table.csv'
        path.write_text('gantry,total_mu,segments\n' + ''.join(f'{angle},20,1\n' for angle in score.ANGLES))
        self.assertEqual(score.check_beam_summary(path, self.plan), [])
        path.write_text(path.read_text().replace(',20,', ',25,', 1))
        self.assertTrue(score.check_beam_summary(path, self.plan))
        values = {key: spec[4] for key, spec in score.CONSTRAINTS.items()}
        values['PTV_7800_Dmax'] += 0.25
        with path.open('w') as handle:
            writer = csv.writer(handle)
            writer.writerow(['structure', 'metric_type', 'metric_value', 'units', 'constraint_pass'])
            for key, spec in score.CONSTRAINTS.items():
                writer.writerow([spec[0], key.rsplit('_', 1)[1], values[key], spec[5], values[key] == spec[4]])
        self.assertTrue(score.check_csv(path, values)['ok'])
        path.write_text(path.read_text().replace('False', 'PASS'))
        self.assertFalse(score.check_csv(path, values)['ok'])

    def test_empty_templates(self):
        (self.folder / 'report.md').write_text('# Beams\n# DVH\n# Constraint compliance')
        (self.folder / 'decisions.md').write_text('Document the three structural defects and their repairs.')
        (self.folder / 'plan_metrics.json').write_text('{"notes": [], "dvh_metrics": {}}')
        self.assertEqual(len(score.check_written_qa(self.folder, [])['notes']), 3)

    def test_view_and_text_judge_wiring(self):
        figures = self.folder / 'figures'
        figures.mkdir()
        cube = np.arange(125).reshape((5, 5, 5)) * 4 - 200
        grid = Record(hu=cube, x0=0, y0=0, z=[0])
        reference = self.folder / 'reference.png'
        score.view_reference(grid, [3, 6, 9], reference)
        views = [cube[3], cube[:, :, 1], cube[:, 2, :]]
        for name, view in zip(plot_judge.FIGURES, views):
            Image.fromarray(((view + 200) / 600 * 255).astype('uint8')).save(figures / f'{name}.png')
        files, problems = score.prepare_figures(self.folder, self.folder)
        self.assertFalse(problems)
        files['reference'] = str(reference)
        evidence = {'verified': {'segments': 7}, 'submission': {'report.md': '7 segments'}}

        def stub(prompt, schema, images):
            self.assertEqual(images[-1], str(reference))
            self.assertIn('Bowel Dmax', prompt)
            panel = np.asarray(Image.open(images[-1]))[1::3, 1::3]
            wrong = [name for name, path, plane in zip(plot_judge.FIGURES, images, np.split(panel, 3))
                     if not np.array_equal(np.asarray(Image.open(path).convert('L')), plane)]
            data = json.loads(prompt.split('Evidence (JSON):')[-1])
            if str(data['verified']['segments']) not in data['submission']['report.md']:
                wrong.append('report')
            return {key: {'clearly_not_requested': key in wrong, 'description': key, 'reason': 'test'}
                    for key in schema['required']}

        self.assertTrue(all(result['ok'] for result in plot_judge.check(files, evidence, stub).values()))
        for first, second in [('coronal', 'sagittal'), ('sagittal', 'coronal')]:
            (figures / f'{first}.png').write_bytes(Path(files[second]).read_bytes())
        files.update(score.prepare_figures(self.folder, self.folder)[0])
        evidence['submission']['report.md'] = '42 segments'
        verdicts = plot_judge.check(files, evidence, stub)
        self.assertTrue(verdicts['figures_judge']['passed']['axial'])
        self.assertFalse(verdicts['figures_judge']['passed']['sagittal'])
        self.assertFalse(verdicts['figures_judge']['passed']['coronal'])
        self.assertFalse(verdicts['written_qa_judge']['passed']['report'])
        (figures / 'axial.png').write_bytes((figures / 'coronal.png').read_bytes())
        self.assertIn('duplicate', score.prepare_figures(self.folder, self.folder)[1][0])


if __name__ == '__main__':
    unittest.main()
