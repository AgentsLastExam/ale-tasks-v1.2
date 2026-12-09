"""v1.1's timbre score (audio_score.py), unchanged in substance: each fixed reference passage
scores the lower of delivered/reference and native/reference with the spectral-envelope metric
(audio_metrics.py); passages average within a stem, stems average equally, and a stem without a
valid delivery scores 0 in the unchanged denominator. Only the async wrapper and v1.1's
infrastructure-error class are gone: a failure raises, and the verifier reports an error."""

import hashlib
import json
from pathlib import Path

import numpy as np

import audio_metrics
from equivalence import compare_pcm

RUBRIC = Path(__file__).with_name("rubric.txt").read_text()


def score_window(reference: Path, delivered: Path, native: Path, receipt: Path) -> dict:
    paths = {"reference": reference, "delivery": delivered, "native": native}
    decoded = {}
    for label, path in paths.items():
        try:
            decoded[label] = audio_metrics.read_audio(path)
        except ValueError:
            if label != "native":
                raise
            # rebuild: a project whose own render is not finite plays nothing usable
            decoded[label] = (np.zeros((1, 1)), 22050)
    before, before_rate = decoded["reference"]
    if np.all(before == before[0]):
        raise ValueError("Reference contains only silence or constant DC")
    provenance = {
        "protocol": audio_metrics.VERSION,
        "algorithm_sha256": hashlib.sha256(Path(audio_metrics.__file__).read_bytes()).hexdigest(),
        "rubric_sha256": hashlib.sha256(RUBRIC.encode()).hexdigest(),
        **{
            label + "_sha256": hashlib.sha256(path.read_bytes()).hexdigest()
            for label, path in paths.items()
        },
    }
    components = {}
    for label in ("delivery", "native"):
        after, after_rate = decoded[label]
        if np.all(after == after[0]):
            components[label] = {"score": 0.0, "route": "silent_candidate"}
            continue
        if before_rate == after_rate and np.array_equal(before, after):
            components[label] = {"score": 1.0, "route": "exact_decoded_pcm"}
            continue
        proof = compare_pcm(reference, paths[label], allow_float_quantization=True)
        if proof["equivalent"]:
            components[label] = {"score": 1.0, "route": "analytic_quantization", "guard": proof}
        else:
            components[label] = audio_metrics.compare_audio(before, before_rate, after, after_rate)
    delivery_samples, delivery_rate = decoded["delivery"]
    native_samples, native_rate = decoded["native"]
    if delivery_rate == native_rate and np.array_equal(delivery_samples, native_samples):
        components["native"] = {**components["delivery"], "reused_identical_audio": True}
    elif components["native"]["route"] != "silent_candidate":
        proof = compare_pcm(delivered, native, allow_float_quantization=True)
        if proof["equivalent"]:
            components["native"] = {
                **components["delivery"],
                "reused_analytic_equivalence": True,
                "delivery_native_equivalence": proof,
            }
    result = {
        **provenance,
        **components,
        "score": min(component["score"] for component in components.values()),
    }
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps(result, indent=2, default=str) + "\n")
    return result


def score_delivery(delivery: dict, evidence: Path) -> float:
    scores = []
    for stem_index, stem in enumerate(delivery["stems"]):
        if not stem["reference_audio"]["audible"]:
            continue
        windows = []
        if stem["valid"]:
            if not stem["passages"]:
                raise RuntimeError("Active reference has no fixed passages")
            for index, passage in enumerate(stem["passages"]):
                if not passage.get("native_path"):
                    raise RuntimeError("Evaluator-native audio passage is missing")
                windows.append(score_window(
                    Path(passage["reference_path"]), Path(passage["candidate_path"]),
                    Path(passage["native_path"]), evidence / f"audio-{stem_index:03d}-{index}.json",
                ))
        score = sum(window["score"] for window in windows) / len(windows) if windows else 0.0
        scores.append(score)
        stem["timbre_score"] = score
        stem["passage_scores"] = [round(window["score"], 4) for window in windows]
    if not scores:
        raise RuntimeError("No active reference stems")
    return sum(scores) / len(scores)
