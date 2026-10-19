"""Oracle-only scorer probe using the protected gold, not a causal estimator."""

import csv
import sys
from pathlib import Path


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    test_dir, destination = map(Path, sys.argv[1:])
    with (test_dir / "test.csv").open(encoding="utf-8-sig", newline="") as stream:
        keys = {(row["replication"], row["unit_id"]) for row in csv.DictReader(stream)}
    with (Path(__file__).parent / "oracle_gold.csv").open(
        encoding="utf-8-sig", newline=""
    ) as stream:
        gold = list(csv.DictReader(stream))
    if {(row["replication"], row["unit_id"]) for row in gold} != keys:
        raise ValueError("Test fixture does not match the protected oracle")
    predictions = [
        {
            "replication": row["replication"],
            "unit_id": row["unit_id"],
            "mu0_hat": row["mu0"],
            "mu1_hat": row["mu1"],
            "ite_hat": float(row["mu1"]) - float(row["mu0"]),
        }
        for row in gold
    ]
    write_csv(
        destination,
        ["replication", "unit_id", "mu0_hat", "mu1_hat", "ite_hat"],
        predictions,
    )
    artifacts = destination.parent / "artifacts"
    write_csv(
        artifacts / "model_selection.csv",
        [
            "candidate_id",
            "method_name",
            "selection_objective",
            "selected",
            "valid_rows",
        ],
        [
            {
                "candidate_id": 1,
                "method_name": "scoring_probe",
                "selection_objective": 0,
                "selected": True,
                "valid_rows": len(gold),
            },
            {
                "candidate_id": 2,
                "method_name": "scoring_probe",
                "selection_objective": 1,
                "selected": False,
                "valid_rows": len(gold),
            },
        ],
    )
    replications = sorted({row["replication"] for row in gold}, key=int)
    write_csv(
        artifacts / "overlap_diagnostics.csv",
        ["replication", "bin_id", "propensity_mean", "n_treated", "n_control"],
        [
            {
                "replication": replication,
                "bin_id": bin_id,
                "propensity_mean": (bin_id + 0.5) / 5,
                "n_treated": 1,
                "n_control": 1,
            }
            for replication in replications
            for bin_id in range(5)
        ],
    )
    write_csv(
        artifacts / "subgroup_ite.csv",
        ["subgroup_name", "subgroup_value", "n", "mean_ite_hat", "std_ite_hat"],
        [
            {
                "subgroup_name": name,
                "subgroup_value": "probe",
                "n": len(gold),
                "mean_ite_hat": 0,
                "std_ite_hat": 0,
            }
            for name in ("synthetic_a", "synthetic_b")
        ],
    )
    (artifacts / "run_notes.txt").write_text(
        "This oracle-only scoring probe copies protected ground truth. "
        "The method, validation, overlap, and subgroup artifacts are synthetic "
        "and do not represent an independent causal estimation experiment.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
