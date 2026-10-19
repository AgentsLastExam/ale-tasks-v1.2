"""Generate an oracle-only scorer probe, not a MERFISH image-analysis solution.

The decoded calls are copied from the protected benchmark and the masks are
synthetic rectangles. Never put these generated files in the solver image.
"""

from __future__ import annotations

import array
import csv
import json
import struct
import sys
from pathlib import Path

SIZE = 2048
START = 100
STEP = 370
WIDTH = 260
N_SIDE = 5
COLUMNS = ["gene", "x", "y", "is_exact", "total_magnitude"]


def cell_label(x: float, y: float) -> int:
    if not (0 <= x < SIZE and 0 <= y < SIZE):
        return 0
    xi, yi = round(x), round(y)
    column, dx = divmod(xi - START, STEP)
    row, dy = divmod(yi - START, STEP)
    if 0 <= row < N_SIDE and 0 <= column < N_SIDE and dx < WIDTH and dy < WIDTH:
        return row * N_SIDE + column + 1
    return 0


def write_mask(destination: Path) -> None:
    mask = array.array("H", [0]) * (SIZE * SIZE)
    for row in range(N_SIDE):
        for column in range(N_SIDE):
            label = row * N_SIDE + column + 1
            fill = array.array("H", [label]) * WIDTH
            x, y = START + column * STEP, START + row * STEP
            for line in range(y, y + WIDTH):
                start = line * SIZE + x
                mask[start : start + WIDTH] = fill
    if sys.byteorder != "little":
        mask.byteswap()
    # A single uncompressed unsigned 16-bit grayscale TIFF strip.
    tags = [
        (256, 4, SIZE),
        (257, 4, SIZE),
        (258, 3, 16),
        (259, 3, 1),
        (262, 3, 1),
        (273, 4, 0),
        (277, 3, 1),
        (278, 4, SIZE),
        (279, 4, SIZE * SIZE * 2),
        (284, 3, 1),
    ]
    offset = 8 + 2 + 12 * len(tags) + 4
    with destination.open("wb") as out:
        out.write(b"II" + struct.pack("<HIH", 42, 8, len(tags)))
        for tag, kind, value in tags:
            out.write(
                struct.pack("<HHII", tag, kind, 1, offset if tag == 273 else value)
            )
        out.write(struct.pack("<I", 0))
        mask.tofile(out)


def main(reference: Path, codebook_path: Path, output: Path) -> None:
    codebook = json.loads(codebook_path.read_text())
    genes = [
        item["target"]
        for item in codebook["mappings"]
        if not item["target"].startswith("Blank-")
    ]
    gene_index = {gene: index for index, gene in enumerate(genes)}
    if len(genes) != 130 or len(gene_index) != len(genes):
        raise ValueError("Unexpected codebook")
    output.mkdir(parents=True, exist_ok=False)
    counts = [[0] * len(genes) for _ in range(N_SIDE * N_SIDE)]
    total = blanks = exact = real = assigned = 0
    with (
        reference.open(newline="") as source,
        (output / "decoded_transcripts.csv").open("w", newline="") as target,
    ):
        reader = csv.DictReader(source)
        if not set(COLUMNS).issubset(reader.fieldnames or []):
            raise ValueError("Missing reference columns")
        writer = csv.DictWriter(target, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        for item in reader:
            writer.writerow({column: item[column] for column in COLUMNS})
            total += 1
            gene = item["gene"]
            blanks += gene.startswith("Blank-")
            exact += int(item["is_exact"])
            if gene in gene_index:
                real += 1
                label = cell_label(float(item["x"]), float(item["y"]))
                if label:
                    assigned += 1
                    counts[label - 1][gene_index[gene]] += 1
    if not total or not real:
        raise ValueError("Empty benchmark")
    with (output / "cell_by_gene.csv").open("w", newline="") as target:
        writer = csv.writer(target, lineterminator="\n")
        writer.writerow(["cell_id", *genes])
        for index, row in enumerate(counts, 1):
            writer.writerow([index, *row])
    metrics = {
        "total_decoded_transcripts": total,
        "blank_rate": blanks / total,
        "exact_match_fraction": exact / total,
        "n_cells": len(counts),
        "assigned_fraction": assigned / real,
        "mean_transcripts_per_cell": assigned / len(counts),
    }
    (output / "quality_metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    write_mask(output / "segmentation.tiff")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: generate_probe.py REFERENCE CODEBOOK OUTPUT_DIRECTORY")
    main(*(Path(argument) for argument in sys.argv[1:]))
