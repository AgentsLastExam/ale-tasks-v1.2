"""Replay the circuit sampler, not submitted programs or native libraries."""

import hashlib
import random
import re

import numpy as np
import stim
from scipy.sparse import csc_matrix, csr_matrix


class InvalidEvidence(ValueError):
    pass


def sampling_plan(record, first_seed, used, shots):
    streams = record.get("streams")
    if not isinstance(streams, list) or not streams:
        raise InvalidEvidence("missing sampling streams")
    total = 0
    for position, stream in enumerate(streams):
        if not isinstance(stream, dict):
            raise InvalidEvidence("invalid sampling stream")
        seed, batches = stream.get("seed"), stream.get("batches")
        if type(seed) is not int or not 0 <= seed < 2**64 or seed in used:
            raise InvalidEvidence("invalid or reused sampler seed")
        if position == 0 and seed != first_seed:
            raise InvalidEvidence("first sampler seed differs from sampling_seeds")
        used.add(seed)
        if not isinstance(batches, list) or not batches or any(
            type(size) is not int or not 1 <= size <= shots for size in batches
        ):
            raise InvalidEvidence("invalid sample call sizes")
        total += sum(batches)
    if total != shots:
        raise InvalidEvidence(f"sampling streams cover {total}, expected {shots} shots")
    return streams


def replay_samples(text, backend, streams):
    if backend != stim.Circuit.__module__:
        raise InvalidEvidence("sampler backend differs from the pinned task runtime")
    circuit = stim.Circuit(text)
    detectors, actual = [], []
    for stream in streams:
        sampler = circuit.compile_detector_sampler(seed=stream["seed"])
        for size in stream["batches"]:
            syndrome, observed = sampler.sample(size, separate_observables=True, bit_packed=True)
            detectors.append(syndrome)
            actual.append(observed)
    return np.vstack(detectors), np.vstack(actual).ravel()


def read_predictions(data, shots):
    if not isinstance(data, str) or len(data) != shots * 2 or not re.fullmatch('[a-fA-F0-9]+', data):
        raise InvalidEvidence(f"expected {shots} hex-encoded prediction bytes")
    return np.frombuffer(bytes.fromhex(data), dtype=np.uint8)


def project(data, detectors, check, masks):
    if len(data) % 2:
        raise InvalidEvidence("truncated correction file")
    words = np.frombuffer(data, dtype="<u2")
    ends = np.flatnonzero(words == 65535)
    if len(ends) != len(detectors) or ends[-1] != len(words) - 1:
        raise InvalidEvidence("expected one terminated correction per shot")
    predicted = np.empty(len(ends), np.uint8)
    for start in range(0, len(ends), 250):
        stop = min(len(ends), start + 250)
        first = ends[start - 1] + 1 if start else 0
        chunk = words[first:ends[stop - 1] + 1]
        columns = chunk[chunk != 65535]
        if np.any(columns >= check.shape[1]):
            raise InvalidEvidence("fault index outside the folded decoder model")
        offsets = np.r_[0, ends[start:stop] - first - np.arange(stop - start)]
        faults = csr_matrix((np.ones(len(columns), np.uint8), columns, offsets),
                            shape=(stop - start, check.shape[1]))
        if not faults.has_canonical_format:
            raise InvalidEvidence("fault indices must be strictly increasing within each shot")
        recovered = (faults @ check.T).toarray() & 1
        packed = np.packbits(recovered, axis=1, bitorder="little")
        wrong = np.flatnonzero(np.any(packed != detectors[start:stop], axis=1))
        if wrong.size:
            raise InvalidEvidence(f"correction does not solve sampled syndrome at shot {start + wrong[0]}")
        for index in range(stop - start):
            selected = columns[offsets[index]:offsets[index + 1]]
            predicted[start + index] = np.bitwise_xor.reduce(masks[selected], initial=0)
    return predicted


def check_record(text, backend, record, first_seed, used, shots, failures, data, model):
    if not isinstance(record, dict):
        raise InvalidEvidence("missing shot record")
    check, priors, masks = model
    if type(record.get("fault_columns")) is not int or record["fault_columns"] != len(priors):
        raise InvalidEvidence("wrong number of fault columns for the folded decoder model")
    streams = sampling_plan(record, first_seed, used, shots)
    detectors, actual = replay_samples(text, backend, streams)
    digest = hashlib.sha256(detectors.tobytes() + actual.tobytes()).hexdigest()
    predicted = project(data, detectors, check, masks)
    counted = int(np.count_nonzero(actual != predicted))
    if counted != failures:
        raise InvalidEvidence(f"shot records give {counted} failures, CSV gives {failures}")
    if np.any(predicted[~detectors.any(axis=1)]):
        raise InvalidEvidence("nonzero logical prediction for zero syndrome")
    return detectors, predicted, digest


def fault_model(folded):
    model = folded.detector_error_model(decompose_errors=False).flattened()
    detectors, offsets, priors, masks = [], [0], [], []
    for instruction in model:
        if instruction.type != "error":
            continue
        mask = 0
        for target in instruction.targets_copy():
            if target.is_relative_detector_id():
                detectors.append(target.val)
            elif target.is_logical_observable_id():
                mask ^= 1 << target.val
        priors.append(instruction.args_copy()[0])
        masks.append(mask)
        offsets.append(len(detectors))
    check = csc_matrix((np.ones(len(detectors), np.uint8), detectors, offsets),
                       shape=(model.num_detectors, len(priors)))
    return check, np.array(priors), np.array(masks, np.uint8)


def spot_check(model, detectors, predicted, decoder_type):
    check, priors, masks = model
    decoder = decoder_type(check, priors, max_iter=200, ms_scaling_factor=0.625, osd_order=5)
    rng = random.Random(hashlib.sha256(predicted.tobytes() + detectors.tobytes()).digest())
    positions = [rng.randrange(start, start + 625) for start in range(0, 5000, 625)]
    differences = []
    for shot in positions:
        syndrome = np.unpackbits(detectors[shot], bitorder="little", count=check.shape[0])
        correction, _ = decoder.decode(syndrome)
        supplied = int(np.bitwise_xor.reduce(masks[correction.astype(bool)], initial=0))
        if predicted[shot] != supplied:
            differences.append({"shot": shot, "submitted": int(predicted[shot]), "supplied": supplied})
    return positions, differences
