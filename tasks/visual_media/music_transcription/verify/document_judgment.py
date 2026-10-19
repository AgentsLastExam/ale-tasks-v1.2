"""Recover the release's typed document-review response from ALE's judge verdict."""
import json


def decode_document_judgment(score, reasoning):
    """Decode compact evidence; malformed or inconsistent judgments are infrastructure errors."""
    try:
        review = json.loads(reasoning)
    except (TypeError, ValueError) as exc:
        raise RuntimeError('Document judge returned invalid or truncated JSON evidence') from exc
    if not isinstance(review, dict):
        raise RuntimeError('Document judge evidence must be an object')
    coverage = review.get('part_coverage')
    if not isinstance(coverage, list):
        raise RuntimeError('Document judge did not provide part coverage')
    fields = ('part_id', 'complete', 'first_page', 'last_page', 'staff', 'evidence')
    entries = []
    for entry in coverage:
        if not isinstance(entry, list) or len(entry) != len(fields):
            raise RuntimeError('Document judge returned malformed part evidence')
        entries.append(dict(zip(fields, entry)))
    review['part_coverage'] = entries
    for field in ('notation_ui', 'same_score', 'complete_pdf'):
        if type(review.get(field)) is not bool:
            raise RuntimeError(f'Document judge did not return a boolean {field}')
    layout = review.get('layout_score')
    if type(layout) not in (int, float) or layout not in (0, .5, 1):
        raise RuntimeError('Document judge did not return a rubric layout score')
    # Check the transport verdict agrees with the original conjunction. The
    # original validator subsequently checks every identity, page and evidence.
    passed = all(review[field] for field in ('notation_ui', 'same_score', 'complete_pdf'))
    passed = passed and all(entry.get('complete') is True for entry in entries)
    expected = {0: .25, .5: .5, 1: 1}[layout] if passed else 0
    if score != expected:
        raise RuntimeError('Document judge rubric conflicts with its structured evidence')
    return review
