"""Recover the release's visual checks from ALE's recorded judge reasoning."""

import json


def decode_visual_judgment(score, reasoning, labels, checks):
    """Reject incomplete or contradictory transport responses as judge failures."""
    try:
        answer = json.loads(reasoning)
    except (TypeError, ValueError) as exc:
        raise RuntimeError('Visual judge returned invalid or truncated JSON evidence') from exc
    if not isinstance(answer, dict):
        raise RuntimeError('Visual judge evidence must be an object')
    if not isinstance(answer.get('reason'), str) or not answer['reason'].strip():
        raise RuntimeError('Visual judge did not return an evidence reason')
    matches = answer.get('label_matches')
    # The original label strings remain in the prompt and image comparisons;
    # transmit only their ordered judgments so long labels cannot truncate the
    # SDK's recorded reasoning. Reconstruct the release's exact response shape.
    if (not isinstance(matches, list) or len(matches) != len(labels)
            or any(type(value) is not bool for value in matches)):
        raise RuntimeError('Visual judge did not compare each submitted label')
    answer['label_matches'] = matches = dict(zip(labels, matches, strict=True))
    if any(type(answer.get(key)) is not bool for key in checks):
        raise RuntimeError('Visual judge did not return the required boolean checks')
    if answer['label_associations'] != all(matches.values()):
        raise RuntimeError('Visual judge returned contradictory label checks')
    expected = 1.0 if all(answer[key] for key in checks) else 0.0
    if score != expected:
        raise RuntimeError('Visual judge rubric conflicts with its structured evidence')
    return answer
