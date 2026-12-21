import unittest

import scoring


STOCK = r'C:\lib\sym\PowerProducts\LTM4648.asy'
METERS = scoring.Meters('vo', 'vi', 'in')


def circuit(load):
    ports = ['0'] * scoring.MODULE_PORTS
    for pin, name in [('Track/SS', 'ss'), ('FB', 'fb'), ('Vin', 'in'), ('Vout', 'out')]:
        ports[scoring.PIN[pin] - 1] = name
    return f'''* netlist review fixture
XU1 {' '.join(ports)} LTM4648
Vin in 0 DC {{2 * base}}
Rfb 0 fb {{6k65 / scale}}
Cin in 0 22u
Cout out 0 100u
Css ss 0 {{scale * 1n}}
{load}
.param target=1.5 amps = 10 resistance = target / amps
.param base={{5/2}} scale=1
.tran 0 {{scale * 1m}} 0 20n startup
* Library below included based on ModelFile attribute of instance XU1 ({STOCK})
.lib LTM4648.sub
.end'''


def waveform(amps, crossing=0.00060):
    time = [0, crossing, 0.00068] + [tick / 100000 for tick in range(70, 101)]
    size = len(time)
    traces = {'time': time, 'V(out)': [0, 1.485] + [1.5] * (size - 2),
              'I(vo)': [12] * size, 'V(in)': [5] * size, 'I(vi)': [4] * size}
    for name, current in amps.items():
        traces[f'I({name})'] = [current] * size
    return traces


class ScoringTests(unittest.TestCase):
    def test_saved_analysis_and_optional_measurements(self):
        original = circuit('RL out 0 150m')
        cases = [(original, 1.00),
                 (original.replace('.tran ', '.meas tran peak MAX V(out)\n.save V(out)\n.tran '), 1.00),
                 (original.replace('.tran ', '* .tran '), .90)]
        for text, expected in cases:
            with self.subTest(text=text):
                net = scoring.parse(text)
                review = scoring.review(net, STOCK)
                self.assertFalse(review.violations)
                self.assertEqual(review.tran['ok'], expected == 1.00)
                independent, _ = scoring.simulation_netlist(net, review.module, review.load)
                directives = [line for line in independent.splitlines() if line.startswith('.tran ')]
                self.assertEqual(directives, ['.tran 1m startup'])
                self.assertNotIn('.meas ', independent)
                self.assertEqual(independent.count('.save '), 1)
                measured = scoring.measure(waveform({'RL': 10}), METERS, review.load.names)
                self.assertTrue(scoring.module_delivers(measured)[0])
                points = scoring.l2_points(review.tran['ok'], True, measured)
                self.assertAlmostEqual(.1 * sum(review.checks.values()) + sum(points.values()), expected)

    def test_equivalent_banks_and_wrong_totals(self):
        cases = [
            ('Rload out 0 150m', {'Rload': 10}, 1.0),
            ('RL 0 OUT {1.5 / 10}', {'RL': -10}, 1.0),
            ('RL out 0 {Resistance}', {'RL': 10}, 1.0),
            ('Ra out 0 .3\nRb 0 out {2*resistance}', {'Ra': 5, 'Rb': -5}, 1.0),
            ('Ra out mid 50m\nRb mid 0 200m\nRc 0 mid .20', {'Ra': 10}, 1.0),
            ('Rload out 0 .15\nRextra out 0 .75', {'Rload': 10, 'Rextra': 2}, .75),
            ('Roff out 0 .15625', {'Roff': 9.6}, .90),
        ]
        for load, amps, expected in cases:
            with self.subTest(load=load):
                net = scoring.parse(circuit(load))
                review = scoring.review(net, STOCK)
                self.assertFalse(review.violations)
                self.assertTrue(review.tran['ok'])
                branches = review.load.names
                self.assertCountEqual(branches, amps)
                text, meters = scoring.simulation_netlist(net, review.module, review.load)
                saved = next(line.split()[1:] for line in text.splitlines() if line.startswith('.save '))
                self.assertCountEqual(saved, ['V(out)', 'V(in)', f'I({meters.vout})', f'I({meters.vin})']
                                      + [f'I({name})' for name in amps])
                self.assertEqual(review.checks['rload_out_to_ground'], expected == 1)
                measured = scoring.measure(waveform(amps), METERS, branches)
                self.assertTrue(scoring.module_delivers(measured)[0])
                self.assertAlmostEqual(measured['i_mean'], sum(map(abs, amps.values())))
                points = scoring.l2_points(review.tran['ok'], True, measured)
                self.assertEqual(points['load_current'], .15 if expected != .75 else 0)
                self.assertAlmostEqual(sum(review.checks.values()) * .1 + sum(points.values()), expected)

    def test_static_values_and_component_rules(self):
        text = circuit('Rload out 0 {rvalue}\n.param rvalue = (target / amps) * scale')
        net = scoring.parse(text)
        self.assertAlmostEqual(scoring.review(net, STOCK).load.ohms, .15)
        for value in ['{1/0}', '{missing}', '{v(out)}', '{time}', '{1e309}', '{1 +}']:
            self.assertIsNone(scoring.value_of(net, value))
        cycle = scoring.parse('.param ra={rb} rb={ra}')
        self.assertIsNone(scoring.value_of(cycle, '{ra}'))
        for old, new, check in [('22u', '0', 'caps_vin_out_ss'),
                                ('6k65', '10k', 'rfb_fb_to_ground'),
                                ('2 * base', '3 * base', 'source_5v_on_vin')]:
            review = scoring.review(scoring.parse(text.replace(old, new)), STOCK)
            self.assertFalse(review.checks[check])
            if check == 'source_5v_on_vin':
                self.assertTrue(review.violations)
        self.assertTrue(scoring.review(net, 'wrong.asy').violations)
        empty = scoring.review(scoring.parse('Rload out 0'), STOCK)
        self.assertFalse(any(empty.checks.values()))
        self.assertTrue(empty.violations)

    def test_startup_separate_from_late_window(self):
        for crossing, voltage in [(.00060, .20), (.00062, .20), (.000621, 0), (.00066, 0)]:
            with self.subTest(crossing=crossing):
                traces = waveform({'RL': 10}, crossing)
                measured = scoring.measure(traces, METERS, ['RL'])
                self.assertAlmostEqual(measured['startup_ms'], crossing * 1000)
                self.assertTrue(scoring.module_delivers(measured)[0])
                self.assertEqual(scoring.l2_points(True, True, measured), {
                    'tran_and_simulation': .1, 'output_voltage': voltage,
                    'output_ripple': .15, 'load_current': .15})
        traces = waveform({'RL': 10})
        traces['V(out)'][1] = 1.5
        measured = scoring.measure(traces, METERS, ['RL'])
        self.assertAlmostEqual(measured['startup_ms'], .594)
        self.assertAlmostEqual(sum(scoring.l2_points(False, True, measured).values()), .50)
        traces['V(out)'] = [0.1] * len(traces['time'])
        measured = scoring.measure(traces, METERS, ['RL'])
        self.assertIsNone(measured['startup_ms'])
        self.assertEqual(sum(scoring.l2_points(True, True, measured).values()), .10)

    def test_time_weighting_and_interpolation(self):
        time = [0, .00069] + [.00071 + tick * 1e-6 for tick in range(12)] + [.00101]
        values = [(stamp - .0007) / .0003 for stamp in time]
        traces = {'time': time, 'v(out)': [1.4 + .2 * value for value in values],
                  'i(rl)': [-8 - 4 * value for value in values],
                  'i(vo)': [8 + 4 * value for value in values], 'v(in)': [5] * len(time),
                  'i(vi)': [3 + 2 * value for value in values]}
        measured = scoring.measure(traces, METERS, ['RL'])
        self.assertEqual(measured['points'], 12)
        for key, expected in [('v_mean', 1.5), ('ripple_mv', 200), ('i_mean', 10),
                              ('i_module_mean', 10), ('p_module_in_mean', 20)]:
            self.assertAlmostEqual(measured[key], expected)
        self.assertTrue(scoring.module_delivers(measured)[0])
        self.assertEqual(scoring.l2_points(True, True, measured)['output_ripple'], 0)

    def test_incomplete_data_and_inadequate_delivery(self):
        original = waveform({'Ra': 5, 'Rb': -5})
        branches = ['Ra', 'Rb']
        for cut in [slice(None, -1), slice(4, None), slice(None, None, 11)]:
            measured = scoring.measure({key: values[cut] for key, values in original.items()},
                                       METERS, branches)
            self.assertIn('error', measured)
            self.assertFalse(scoring.module_delivers(measured)[0])
        size = len(original['time'])
        for key, values in [('I(vo)', [8] * size), ('I(vi)', [2] * size), ('I(Rb)', []),
                            ('I(Rb)', [float('nan')] * size), ('time', sorted(original['time'], reverse=True))]:
            measured = scoring.measure({**original, key: values}, METERS, branches)
            self.assertFalse(scoring.module_delivers(measured)[0])

    def test_proficiency_boundaries(self):
        for voltage, current in [(1.425, 9), (1.575, 11)]:
            measured = dict(startup_ok=True, v_mean=voltage, i_mean=current, ripple_mv=29.999)
            self.assertAlmostEqual(sum(scoring.l2_points(True, True, measured).values()), .60)
        measured.update(ripple_mv=(1.515 - 1.485) * 1000, i_mean=11.001)
        self.assertAlmostEqual(sum(scoring.l2_points(True, True, measured).values()), .30)
        measured.update(v_mean=1.576, i_mean=10, ripple_mv=1)
        self.assertAlmostEqual(sum(scoring.l2_points(True, True, measured).values()), .10)


if __name__ == '__main__':
    unittest.main()
