import re

def _score(agent: dict, reference: dict) -> float:
    score = 0.0

    if not isinstance(agent, dict):
        return 0.0
    if not isinstance(agent.get("chisel_sources"), list):
        return 0.0
    sources = agent["chisel_sources"]
    pattern = re.compile(r"^Fifo\.scala:\d+:\d+$")
    if not all(isinstance(s, str) and pattern.fullmatch(s) for s in sources):
        return 0.0

    required_fields = {"target_signal", "target_location_in_optimized_sv", "chisel_sources"}
    if not required_fields.issubset(agent.keys()):
        return 0.0

    score += 0.10

    if agent.get("target_signal") == "stateReg == 2'h2":
        score += 0.10

    agent_set = set(agent["chisel_sources"])
    ref_set = set(reference["chisel_sources"])
    if agent_set == ref_set:
        score += 0.80

    return score
