"""Offline component regressions using the task's unmodified data fixtures.

Run with python3 -B tests/regression.py [path-to-task-with-assets].
No calibration scripts, KiCad or submitted code are executed.
"""

import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import assembly
import fabcheck
import manufacturing
import projectcheck
import verify


TASK = Path(__file__).resolve().parents[1]


def fixture(name):
    return TASK / 'calibration' / name / 'assets/files' / verify.OUTPUT.relative_to('/')


def net(name):
    return fabcheck.read_netlist((fixture(name) / 'project.net').read_bytes())


GOOD = 'gui-launcher-and-pcbnew'


class ReleaseTests(unittest.TestCase):
    def test_local_project(self):
        root = fixture('project-in-subfolder') / 'project'
        data = {name: (root / name).read_bytes() for name in verify.PROJECT_FILES}
        assignments = net(GOOD)['footprints']

        def check(inputs, missing=''):
            projectcheck.local_project(inputs, verify.B, TASK / 'tests/assets/gold',
                                       lambda path: None if missing and missing in path else (root / path).read_bytes(),
                                       assignments)

        check(data)
        with self.assertRaises(fabcheck.FabError):
            check(data, 'SF303')
        for name, bad in [('sym-lib-table', None), ('fp-lib-table', data['fp-lib-table'].replace(b'${KIPRJMOD}', b'/tmp')),
                          (verify.PROJECT_FILES[0], b'{}'), ('nav_local_symbols.kicad_sym', b'(kicad_symbol_lib)')]:
            with self.subTest(name=name), self.assertRaises(fabcheck.FabError):
                check({**data, name: bad})
        board = verify.PROJECT_FILES[2]
        with self.assertRaises(fabcheck.FabError):
            check({**data, board: data[board].replace(b'(path "/', b'(path "/other-sheet/')})

    def test_project_rules(self):
        filename = verify.PROJECT_FILES[0]
        baseline = json.loads((TASK / 'tests/assets/gold' / filename).read_bytes())
        ignored = json.loads((fixture('tamper-project-ignores-rules') / filename).read_bytes())
        saved = copy.deepcopy(baseline)
        saved['erc']['rule_severities']['same_local_global_power'] = 'warning'
        for kind in ('erc', 'drc'):
            projectcheck.check_rule_settings(saved, baseline, kind)
            with self.assertRaises(fabcheck.FabError):
                projectcheck.check_rule_settings(ignored, baseline, kind)
        saved['board']['design_settings']['rules']['min_hole_clearance'] = 0
        saved['erc']['erc_exclusions'].append('hidden')
        for kind in ('erc', 'drc'):
            with self.assertRaises(fabcheck.FabError):
                projectcheck.check_rule_settings(saved, baseline, kind)

    def test_netlist(self):
        saved = net('netlist-kicad-xml')
        for name in [GOOD, 'netlist-kicad-xml']:
            self.assertFalse(projectcheck.netlist_problems(net(name), saved, saved))
        for name in ['non-target-value-changed', 'wrong-u4-pin-nets', 'netlist-from-unrepaired-schematic']:
            self.assertTrue(projectcheck.netlist_problems(net(name), saved, saved))
        self.assertTrue(projectcheck.netlist_problems(saved, net('wrong-u4-pin-nets'), saved))
        incomplete = copy.deepcopy(saved)
        del incomplete['components']['R1']
        self.assertTrue(projectcheck.netlist_problems(incomplete, saved, saved))

    def test_reports(self):
        for kind in ['erc', 'drc']:
            def report(name):
                return json.loads((fixture(name) / (kind + '.json')).read_bytes())

            rerun = report(GOOD)
            if kind == 'erc':
                errors = copy.deepcopy(rerun)
                errors['included_severities'] = ['error']
                for sheet in errors['sheets']:
                    sheet['violations'] = [item for item in sheet['violations'] if item['severity'] == 'error']
                projectcheck.reconcile_report(errors, rerun, kind)
            for name in ['reports-absolute-source', 'gold-kicad909-default-exports', 'gold-kicad1000-default-exports']:
                projectcheck.reconcile_report(report(name), rerun, kind)
            with self.assertRaises(fabcheck.FabError):
                projectcheck.reconcile_report(report('unrepaired-input'), rerun, kind)
        changed = copy.deepcopy(rerun)
        changed['violations'][0]['items'][0]['uuid'] = 'another-component'
        self.assertTrue(projectcheck.differences(projectcheck.findings(changed, 'violations'),
                                                 projectcheck.findings(rerun, 'violations')))
        with self.assertRaises(fabcheck.FabError):
            projectcheck.reconcile_report(changed, rerun, 'drc')

    def test_preservation(self):
        pad = dict(number='', net='', shape='circle', front=True, back=True, round_drill=True,
                   plated=False, x=4, y=4, drill_x=3.1, drill_y=3.1, size_x=3.1, size_y=3.1, rot=0)
        hole = dict(ref='ST1', fpid='Standoff', layer='F.Cu', rot=0, x=4, y=4, pads=[pad])
        logo = dict(hole, ref='G***', fpid='Logo', pads=[])
        original = dict(footprints=[hole, logo, dict(logo, x=8)], edges=[], nets=[])
        reverse = copy.deepcopy(original)
        reverse['footprints'].reverse()
        self.assertTrue(verify.pcb_preserved(reverse, original, original, {}))
        reverse['footprints'][-1]['pads'][0].update(drill_x=2, drill_y=2)
        self.assertFalse(verify.pcb_preserved(reverse, original, original, {}))
        moved = dict(hole, x=5, pads=[dict(pad, x=5)])
        self.assertTrue(verify.same_pads(moved, hole, relative=True))
        self.assertFalse(verify.same_pads(moved, hole))
        self.assertFalse(verify.pcb_preserved(dict(original, footprints=[moved, *original['footprints'][1:]]),
                                              original, original, {}))
        connector = dict(hole, ref='J1', fpid='Header', pads=[dict(pad, number='1', plated=True)])
        healthy = dict(original, footprints=[connector])
        for change in ({'x': 4.2}, {'plated': False}, {'drill_y': 3.8, 'round_drill': False}):
            modified = copy.deepcopy(healthy)
            modified['footprints'][0]['pads'][0].update(change)
            self.assertFalse(verify.pcb_preserved(modified, healthy, healthy, {}))

    def test_pose_boundary(self):
        px, py, angle = verify.U4_POSE
        pads = [dict(number=str(num), net=str(num), copper_links=1) for num in range(1, 17)]
        part = dict(ref='U4', x=px, y=py, rot=angle, flipped=True, layer='B.Cu', pads=pads)
        gold = dict(footprints=[part])
        for sign in (-1, 1):
            for axis in ('x', 'y', 'rot'):
                for delta, allowed in ((0.01, True), (0.010001, False)):
                    moved = dict(part, **{axis: part[axis] + sign*delta})
                    details = {}
                    self.assertEqual(verify.u4_gate(dict(footprints=[moved]), gold, {}, details), allowed)
                    self.assertIn('u4_pose_error', details)

    def test_saved_copper(self):
        fresh = {'F.Cu': 440, 'B.Cu': 310}
        layers = {side: {'saved_fill_mm2': area} for side, area in fresh.items()}
        board = dict(zones=[dict(net='GND', filled_area_mm2=fresh)], saved_zones=dict(layers=layers))
        for area, acceptable in [(310, True), (309, True), (0, False), (200, False)]:
            layers['B.Cu']['saved_fill_mm2'] = area
            self.assertEqual(verify.saved_fill_ok(board, {}), acceptable)

    def test_registration(self):
        def layers(name):
            return verify.layer_files((fixture(name) / 'gerbers').iterdir(), Path.read_bytes)

        page = layers(GOOD)
        aux = layers('gerbers-drill-origin')
        expected = {kind: manufacturing.plot(next(iter(page[kind].values()))) for kind in manufacturing.LAYERS}
        ground = dict(x=150.8175, y=107.05, number='8', net='GND')
        probe = dict(footprints=[dict(ref='U4', pads=[ground])], aux_origin=(135.255, 117.475))
        for plots in (page, aux, layers('gerbers-required-layers-renamed')):
            self.assertTrue(verify.gerbers_ok(plots, expected, probe, {}))
        for kind in manufacturing.LAYERS:
            self.assertFalse(verify.gerbers_ok({**page, kind: aux[kind]}, expected, probe, {}))
        strokes, features, _ = expected['copper_bottom']
        with self.assertRaises(fabcheck.FabError):
            manufacturing.compare_plot((strokes, features, []), expected['copper_bottom'], 'copper_bottom', [ground])
        details = {}
        self.assertTrue(verify.gerbers_ok(aux, expected, probe, details))
        drills = list((fixture(GOOD) / 'drill').glob('*.drl'))
        hits = manufacturing.excellon(drills[0].read_text())
        probe.update(holes=[dict(x=pos[0], y=pos[1], drill=size, plated=plated)
                            for pos, _, size, plated in hits], vias=[])
        previous = verify.OUTPUT
        try:
            verify.OUTPUT = fixture(GOOD)
            self.assertTrue(verify.drill_ok(drills, probe, {'plot_origin_mm': (0, 0)}))
            self.assertFalse(verify.drill_ok(drills, probe, details))
        finally:
            verify.OUTPUT = previous
        relative = [((px-135.255, py-117.475), (px-135.255, py-117.475), size, plated)
                    for (px, py), _, size, plated in hits]
        self.assertTrue(manufacturing.drill_matches(relative, manufacturing.board_drills(probe, details['plot_origin_mm'])))

    def test_slots(self):
        header = 'M48\nMETRIC\nT1C1.0\n%\nG90\nT1\n'
        slot = dict(x=3, y=4, drill=3, drill_y=1, rot=90, plated=True)
        expected = list(manufacturing.board_drills(dict(holes=[slot], vias=[]), (0, 0)))
        for commands in ['X3Y-3G85X3Y-5', 'G00X3Y-5\nM15\nG01X3Y-3\nM16\nG05']:
            text = header + commands + '\nM30'
            self.assertTrue(manufacturing.drill_matches(manufacturing.excellon(text), expected))
            for bad in [text.replace('C1.0', 'C1.2'), text.replace('Y-5', 'Y-4')]:
                self.assertFalse(manufacturing.drill_matches(manufacturing.excellon(bad), expected))

    def test_result_serialization(self):
        probe = dict(aux_origin=[1.25, 2.5], holes=[dict(x=3, y=4, drill=1)], vias=[])
        page, auxiliary = manufacturing.origins(probe)
        for plot, drill in [(page, page), (auxiliary, auxiliary), (auxiliary, page)]:
            details = {'plot_origin_mm': plot}
            data = f'M48\nMETRIC\nT1C1.0\n%\nG90\nT1\nX{3-drill[0]}Y{drill[1]-4}\nM30'.encode()
            with patch.object(verify, 'read', return_value=data):
                matched = verify.drill_ok([Path('test.drl')], probe, details)
            self.assertEqual(matched, plot == drill)
            score = 1.0 if matched else 1.0 - verify.WEIGHTS['drill']
            with patch.object(verify, '_grade', return_value=dict(reward=score, checks={'drill': matched}, details=details)):
                result = verify.verify()
            self.assertEqual(result['reward'], score)
            self.assertEqual(result['checks'], {'drill': matched})
            self.assertEqual(result['details']['plot_origin_mm'], list(plot))
            self.assertEqual(result['details']['drill_origin_mm'], list(drill))
            self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

        errors = dict(x_mm=float('nan'), y_mm=float('inf'), degrees=-float('inf'))
        with patch.object(verify, '_grade', return_value=dict(reward=0.0, checks={}, details={'u4_pose_error': errors})):
            result = verify.verify()
        self.assertEqual(result['details']['u4_pose_error'], dict.fromkeys(errors))
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

    def test_assembly(self):
        chip = dict(ref='U4', flipped=True, rot=180, x=2, y=3, value='chip', fpid='lib:body',
                    pads=[dict(number='1', drill_x=0)])
        probe = dict(footprints=[chip, dict(chip, ref='SW2', flipped=False, rot=0)], aux_origin=(1, 1))
        rows = b'Ref,Val,Package,PosX,PosY,Rot,Side\nU4,chip,body,-1,-2,180,bottom\nSW2,chip,body,1,-2,0,top\n'
        assembly.csv_check(rows, probe)
        for bad in [rows.split(b'SW2')[0], rows.replace(b'180', b'0'), rows.replace(b'1,-2,0', b'2,-3,0')]:
            with self.assertRaises(fabcheck.FabError):
                assembly.csv_check(bad, probe)

    def test_electrical_exports(self):
        pin = dict(x=2, y=3, front=True, back=False, number='1', net='SCL')
        part = dict(x=2, y=3, rot=0, flipped=False, ref='SW2', pads=[pin], fpid='local:switch', value='nav')
        board = dict(footprints=[part], aux_origin=(1, 1))
        xml = b'''<IPC-2581><CadHeader units="MILLIMETER"/>
          <Layer name="F.Cu" side="TOP" layerFunction="CONDUCTOR"/>
          <Package name="switch_2"/>
          <BomItem><RefDes name="SW2"/><Textual textualCharacteristicName="Value" textualCharacteristicValue="nav"/></BomItem>
          <Component refDes="SW2" layerRef="F.Cu" packageRef="switch_2"><Location x="2" y="-3"/></Component>
          <LayerFeature layerRef="F.Cu"><Set net="SCL"><Pad><Location x="2" y="-3"/>
          <PinRef componentRef="SW2" pin="1"/></Pad></Set></LayerFeature></IPC-2581>'''
        records = b'P  UNITS CUST 1\n327SCL              SW2   -1          A01X+002000Y-003000\n999\n'
        assembly.ipc_check(xml, board)
        assembly.d356_check(records, board)
        for bad in [xml.replace(b'SCL', b'SDA'), xml.replace(b'<Location', b'<Xform rotation="90"/><Location', 1),
                    xml.replace(b'nav', b'old'), xml.replace(b'switch_2', b'unrelated')]:
            with self.assertRaises(fabcheck.FabError):
                assembly.ipc_check(bad, board)
        for bad in [records.replace(b'SCL', b'SDA'), records.replace(b'A01', b'A02'), b'999\n']:
            with self.assertRaises(fabcheck.FabError):
                assembly.d356_check(bad, board)


if __name__ == '__main__':
    if len(sys.argv) > 1:
        TASK = Path(sys.argv.pop(1))
    unittest.main()
