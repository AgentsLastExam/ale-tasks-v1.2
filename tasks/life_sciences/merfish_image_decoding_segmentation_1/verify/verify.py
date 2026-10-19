"""Run the unchanged v1.1 MERFISH scorer on captured agent outputs."""
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_merfish import score

OUTPUT = Path('/home/user/merfish_image_decoding_segmentation_1/base/output')
CODEBOOK = Path('/home/user/merfish_image_decoding_segmentation_1/base/input/codebook.json')
REFERENCE = Path('assets/reference')


def main() -> None:
    try:
        result = score(
            decoded_csv_bytes=(OUTPUT / 'decoded_transcripts.csv').read_bytes(),
            segmentation_tiff_bytes=(OUTPUT / 'segmentation.tiff').read_bytes(),
            cell_by_gene_csv_bytes=(OUTPUT / 'cell_by_gene.csv').read_bytes(),
            quality_metrics_json_bytes=(OUTPUT / 'quality_metrics.json').read_bytes(),
            reference_csv_bytes=(REFERENCE / 'benchmark_results.csv').read_bytes(),
            codebook_json_bytes=CODEBOOK.read_bytes(),
        )
        raw = result.to_dict()
        value = 0.0 if result.hard_failed else float(result.score)
    except Exception as exc:
        value = 0.0
        raw = {'score': 0.0, 'reason': str(exc)}
    verification = Verification()
    verification.check('v1_1_score', CheckResult(value, raw_value=raw))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
