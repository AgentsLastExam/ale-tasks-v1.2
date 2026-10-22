"""Run the unmodified v1.1 incident report scorer on the solver's files."""

from pathlib import Path
from ale_verify import write
from score_root_cause_analysis import score_report

ROOT = Path("/home/user/k8s_payment_api_root_cause_analysis/base")


def main() -> None:
    score = 0.0
    components = {}
    try:
        result = score_report(
            (ROOT / "output/root_cause_analysis.json").read_bytes(),
            cluster_state=(ROOT / "input/cluster_state.txt").read_bytes().decode("utf-8-sig"),
            deployment_yaml=(ROOT / "input/deployment.yaml").read_bytes().decode("utf-8-sig"),
            failing_pod_log=(ROOT / "input/failing_pod.log").read_bytes().decode("utf-8-sig"),
        )
        score, components = (float(result.score), result.components)
    except (OSError, UnicodeError):
        pass
    verification = {}
    verification["v1_1_score"] = {"score": score, "raw_value": components}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
