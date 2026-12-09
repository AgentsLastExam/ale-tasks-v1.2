"""Score the two scenario bundles with the rebuilt v1.1 scorer (score_outputs.py).

This verifier runs in its own container and receives only the declared artifacts, the three
deliverables of each scenario at their output/ paths: the base scenario's at the output/ root
and the congested scenario's in output/congested/. The model's inputs and the contract are its
own copies in assets/input/ (checked by SHA-256), so nothing the agent did to its input/ can reach
the score. Each scenario scores 0 or 1 on its own and counts half of the reward. A deliverable
that is missing, not a regular file or does not parse scores that scenario 0 with the reason; a
failure of the verifier's own inputs or model run raises, so no reward is written and the
Episode records a verifier error.
"""

from pathlib import Path

from orbit_verify import write
from score_outputs import score_scenarios

OUTPUT = Path("/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/output")
INPUT = Path(__file__).resolve().parent / "assets" / "input"

results = score_scenarios(output_root=OUTPUT, input_dir=INPUT)
reward = sum(result.score for result in results.values()) / len(results)
write(
    {
        "reward": min(1.0, max(0.0, reward)),
        "reason": "; ".join(f"{scenario}: {result.reason}" for scenario, result in results.items()),
        **{f"{scenario}_score": float(result.score) for scenario, result in results.items()},
        "scenarios": {
            scenario: {"reason": result.reason, "hard_gate": result.hard_gate, "details": result.details}
            for scenario, result in results.items()
        },
    }
)
