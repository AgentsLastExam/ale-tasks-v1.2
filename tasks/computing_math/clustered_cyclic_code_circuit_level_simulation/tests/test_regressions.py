"""Offline checks of the grading rules, without importing submission code."""

import csv
import hashlib
import io
import json
import math
import sys
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import stim

import verify
from circuit_contract import dimensions, merged_terms
from score_logical_error_rates import EXPECTED_COLUMNS, load_trusted, score_table
from shot_audit import InvalidEvidence, check_record, fault_model, replay_samples, spot_check
from source_replay import check_responses


def csv_data(rows, width=11):
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(EXPECTED_COLUMNS[:width])
    writer.writerows(row[:width] for row in rows)
    return stream.getvalue().encode()


class GridTests(unittest.TestCase):
    def setUp(self):
        self.rows = [[str(block), 24, 8, 3, str(Decimal(step) / 20000), 42, 5000, 0, 0, 0, 0]
                     for block in range(3) for step in range(1, 21)]
        self.trusted = load_trusted(csv_data(self.rows, 7), csv_data(self.rows, 8))
        for row in self.rows:
            row[4] = format(float(row[4]), '.17g')

    def test_round_trip(self):
        score = score_table(csv_data(self.rows[::-1]), *self.trusted)
        self.assertTrue(score.passed, score.reasons)
        self.assertEqual(set(score.failures), set(self.trusted[0]))

    def test_duplicate(self):
        self.rows[0][4] = '0.00015'
        self.assertIn('duplicate_row', score_table(csv_data(self.rows), *self.trusted).reasons[0])

    def test_adjacent_float(self):
        self.rows[0][4] = repr(math.nextafter(float(self.rows[0][4]), 1))
        score = score_table(csv_data(self.rows), *self.trusted)
        self.assertFalse(score.passed)
        self.assertIn('extra_rows', score.reasons[1])


class IdentityDecoder:
    def __init__(self, *args, **kwargs):
        pass

    def decode(self, syndrome):
        return np.array([syndrome[0], 0], np.uint8), True


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.text = "R 0 1\nX_ERROR(0.25) 0 1\nM 0 1\nDETECTOR rec[-2]\nOBSERVABLE_INCLUDE(0) rec[-2]\nOBSERVABLE_INCLUDE(7) rec[-1]"
        self.model = fault_model(stim.Circuit(self.text))
        self.backend = stim.Circuit.__module__
        self.record = {"fault_columns": 2, "streams": [
            {"seed": 12, "batches": [1500, 1000]}, {"seed": 13, "batches": [2500]}]}
        detectors, actual = replay_samples(self.text, self.backend, self.record["streams"])
        self.predicted = detectors[:, 0]
        self.failures = int(np.count_nonzero(actual != self.predicted))
        self.records = [(b'\x00\x00' if bit else b'') + b'\xff\xff' for bit in self.predicted]

    def check(self):
        return check_record(self.text, self.backend, self.record, 12, set(), 5000, self.failures,
                            b''.join(self.records), self.model)

    def test_complete_batched_run(self):
        detectors, predicted, digest = self.check()
        np.testing.assert_array_equal(predicted, self.predicted)
        positions, differences = spot_check(self.model, detectors, predicted, IdentityDecoder)
        self.assertEqual([shot // 625 for shot in positions], list(range(8)))
        self.assertEqual(differences, [])
        predictions = predicted[positions].tobytes()
        check_responses(json.dumps([{'sample_sha256': digest, 'predictions': predictions.hex()}]),
                        [(0, digest, predictions)])

    def test_equivalent_corrections(self):
        check, priors, masks = fault_model(stim.Circuit(self.text))
        self.model = check[:, [0, 1, 0]], priors[[0, 1, 0]], masks[[0, 1, 0]]
        self.record['fault_columns'] = 3
        self.records = [record.replace(b'\x00\x00', b'\x02\x00') for record in self.records]
        _, predicted, _ = self.check()
        np.testing.assert_array_equal(predicted, self.predicted)

    def test_short_or_duplicated_half(self):
        self.records = self.records[:2500]
        with self.assertRaisesRegex(InvalidEvidence, 'per shot'):
            self.check()
        self.records *= 2
        with self.assertRaisesRegex(InvalidEvidence, 'syndrome'):
            self.check()

    def test_stale_stream(self):
        self.record['streams'][1]['seed'] = 14
        with self.assertRaisesRegex(InvalidEvidence, 'syndrome'):
            self.check()
        self.record['streams'][1]['seed'] = 12
        with self.assertRaisesRegex(InvalidEvidence, 'reused'):
            self.check()

    def test_wrong_count_or_columns(self):
        self.failures += 1
        with self.assertRaisesRegex(InvalidEvidence, 'CSV gives'):
            self.check()
        self.record['fault_columns'] = 1
        with self.assertRaisesRegex(InvalidEvidence, 'folded'):
            self.check()

    def test_bad_faults(self):
        for words in ([2, 65535], [0, 0, 65535], [1, 0, 65535]):
            self.records[-1] = np.array(words, dtype='<u2').tobytes()
            with self.assertRaisesRegex(InvalidEvidence, 'fault'):
                self.check()

    def test_failed_or_stale_source_replay(self):
        expected = [(26, 'a' * 64, b'\x10')]
        for status, payload in [(1, ''), (0, ''), (0, '[]'),
                                (0, json.dumps([{'sample_sha256': 'b' * 64, 'predictions': '10'}])),
                                (0, json.dumps([{'sample_sha256': 'a' * 64, 'predictions': '00'}]))]:
            with self.assertRaises(InvalidEvidence):
                check_responses(payload, expected, status)


class DecoderReplayTests(unittest.TestCase):
    def test_tied_predictions_targeted_for_replay_not_vetoed(self):
        text = ('R 0 1\nX_ERROR(0.25) 0 1\nM 0 1\nDETECTOR rec[-2] rec[-1]\n'
                'OBSERVABLE_INCLUDE(0) rec[-2]\nOBSERVABLE_INCLUDE(7) rec[-1]')
        circuit = stim.Circuit(text)
        reference = {**dimensions(circuit), 'terms': merged_terms(circuit)}
        alternate = list(range(2, 60, 10))
        manifest = {'sampling_seeds': list(range(60)), 'stim_backend': stim.Circuit.__module__,
                    'shot_records': []}
        files = {'source/simulate.py': b'pass'}
        rows = []
        for index in range(60):
            streams = [{'seed': index, 'batches': [5000]}]
            manifest['shot_records'].append({'streams': streams, 'fault_columns': 2})
            detectors, actual = replay_samples(text, manifest['stim_backend'], streams)
            column = int(index in alternate)
            failures = int(np.count_nonzero((128 if column else 1) * detectors[:, 0] != actual))
            rate = failures / 5000
            rounds = 42 if index % 20 < 10 else 20
            rows.append([str(index // 20), 24, 8, 3, (1 + index % 20) / 20000, rounds, 5000,
                         failures, rate, 1 - (1 - rate)**(1 / rounds), 1 - (1 - rate)**(1 / (8 * rounds))])
            files[f'circuits/row_{index:03}.stim'] = text.encode()
            files[f'corrections/row_{index:03}.bin'] = b''.join(
                (bytes([column, 0]) if bit else b'') + b'\xff\xff' for bit in detectors[:, 0])
        files['simulation_manifest.json'] = json.dumps(manifest).encode()
        files['logical_error_rates_3codes.csv'] = csv_data(rows[::-1])

        def mock_replay(output, requests, expected):
            responses = []
            self.assertEqual([request['row'] for request in requests], alternate)
            for request in requests:
                detectors, actual = replay_samples(text, request['stim_backend'], request['streams'])
                digest = hashlib.sha256(detectors.tobytes() + actual.tobytes()).hexdigest()
                predictions = replay_mask * detectors[request['shots'], 0]
                responses.append({'sample_sha256': digest, 'predictions': predictions.tobytes().hex()})
            check_responses(json.dumps(responses), expected)

        modules = {'decoder_circuit': SimpleNamespace(decoder_circuit=lambda *args: circuit),
                   'fd_wrapper': SimpleNamespace(FastBpOsd=IdentityDecoder)}
        with (patch.dict(sys.modules, modules), patch.object(sys, 'path', sys.path.copy()),
              patch.object(verify, 'ASSETS') as assets,
              patch.object(verify, 'load_reference', return_value=[reference] * 60),
              patch.object(verify, 'read_regular', side_effect=lambda name, *args: (files[name], None)),
              patch.object(verify, 'run_replay', side_effect=mock_replay)):
            assets.__truediv__.return_value.read_bytes.side_effect = [csv_data(rows, 7), csv_data(rows, 8)] * 2
            replay_mask = 128
            result = verify.evaluate()
            self.assertEqual(result['reward'], 1, result['reasons'])
            self.assertEqual(result['shots_checked'], 300000)
            self.assertEqual(result['decoder_shots_compared'], 480)
            self.assertEqual(result['source_rows_replayed'], 6)
            self.assertEqual(result['source_replay_rows'], alternate)
            counts = result['decoder_differences_by_row']
            self.assertEqual(set(counts), {f'{row:03}' for row in alternate})
            self.assertEqual(result['decoder_prediction_differences'], sum(counts.values()))
            for row in counts:
                example = result['decoder_first_difference_by_row'][row]
                self.assertEqual((example['submitted'], example['supplied']), (128, 1))
                self.assertIn(example['shot'], range(5000))
            replay_mask = 1
            result = verify.evaluate()
            self.assertEqual(result['reward'], 0)
            self.assertIn('did not reproduce its logical predictions', result['reasons'][0])


if __name__ == '__main__':
    unittest.main()
