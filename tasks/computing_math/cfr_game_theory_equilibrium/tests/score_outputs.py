"""Evaluator for computing_math/cfr_game_theory_equilibrium: v1.1's scripts/score_outputs.py, rebuilt.

It only parses results.json (json.loads) and recomputes everything from the submitted strategies; it
executes, imports or opens nothing else the agent wrote. verify.py adds replays of both poker
solvers, which run in a jail (isolation.py), and checks their output with this
module's helpers. Scoring is v1.1's: 1.0 when all three tiers pass, 0.67 for tiers 1 and 2, 0.33 for
tier 1 alone, and 0 when tier 1 fails. Changes from v1.1:

- results.json is read as UTF-8, with or without a byte-order mark, or as UTF-16 with a byte-order
  mark, as Windows PowerShell writes it (decode_submission); anything else scores 0. v1.1 read
  UTF-8 only.
- A top-level value that is not a JSON object scores 0 (v1.1 raised AttributeError on `[]`).
- Integer fields (`n_iterations` in tiers 2 and 3, tier 3's `n_information_sets`) accept a float
  with an integral value such as 10000.0, as tier 2's `n_information_sets` and the support indices
  already did; v1.1 failed the tier on 10000.0. A boolean is not an integer.
- Tier 1 supports: an index whose probability is above 1e-8 must be listed and one at or below 0
  must not; an index in (0, 1e-8] may be listed or left out. v1.1 required such tiny positive
  entries to be left out, which failed an exact equilibrium that listed its whole positive support
  and, through the tier-1 gate, zeroed the whole score.
- Probability vectors (tier 1's strategies, every tier-2 and tier-3 information set): a vector is
  valid when it is a flat list of the right length (5 in tier 1, 2 in tier 2, the information set's
  number of legal actions in tier 3) of finite numbers, each at least -1e-9, summing to 1 within
  1e-4. It is then renormalised (round-off below 0 clipped to 0, then divided by its sum), and every
  check, the recomputed exploitability included, uses the renormalised vector, so no wrong strategy
  gets in. Anything else fails its tier with the reason. v1.1 wanted the sum within 1e-6, so a
  policy rounded to 6 decimals failed tier 3; let NaN through to a NaN tier-3 exploitability;
  crashed on a nested list such as [[0.5], [0.5], ...]; and played uniformly at a tier-3 key whose
  vector had the wrong length, which passed unnoticed at an unreachable key.
- Tier 2: v1.1's unstated checks are gone: four information sets within 0.08 of one equilibrium
  family's values, and the strategy's expected value within 0.01 of -1/18. The recomputed
  exploitability (< 0.01) already decides equilibrium quality, and the spec says no closed-form
  mixture is required. The reported game value must still match the strategy's own value within 0.01.
- Tier 2's `average_strategy` must define all 12 information sets, as the spec's acceptance criteria
  say; a missing one fails the tier. v1.1 played uniformly at a missing key, so the equilibrium at
  alpha = 1/6, whose Q|pb is [0.5, 0.5], passed with Q|pb left out.
- Reported `final_exploitability` (tiers 2 and 3) must match the recomputed exploitability within
  0.001 (v1.1: 0.01 and 0.02, so a guessed figure passed). Both tiers recompute
  (BR0_payoff + BR1_payoff) / 2 = (br0 - br1_p0) / 2 in Player 0's terms, the definition the spec
  gives in Tier 2 and now repeats for Tier 3. 0.001 is far above JSON round-off and the agreement of
  independent best-response implementations (6e-15), and well below the reports v1.1 let through.
- Tier 3: the keys of `average_strategy` must be exactly the 504 legal information sets; missing and
  unknown keys are reported. v1.1 checked only the count and played uniformly at every key it did not
  recognise, so a policy keyed after the spec's old, illegal example `1:cr/3:` failed on its
  exploitability without saying why.
- Tier 3: `game_params` must hold the six listed keys with the listed values; other keys (such as
  "n_players": 2) are ignored. v1.1 required the whole object to be equal.
- `n_iterations` is at most 10,000 in Tier 2 and 500,000 in Tier 3 (v1.1: any count >= 1).
"""

import codecs
import json
import math
from dataclasses import dataclass

import numpy as np


PAYOFF_MATRIX = np.array(
    [
        [3.0, -2.0, 5.0, 1.0, -4.0],
        [-1.0, 4.0, -3.0, 2.0, 6.0],
        [7.0, -5.0, 0.0, -1.0, 3.0],
        [-6.0, 8.0, 2.0, 4.0, -2.0],
        [1.0, 3.0, -7.0, 5.0, 0.0],
    ],
    dtype=float,
)

KUHN_CARDS = ["J", "Q", "K"]
KUHN_RANK = {"J": 0, "Q": 1, "K": 2}
KUHN_TERMINALS = frozenset(["pp", "pbp", "pbb", "bp", "bb"])
KUHN_INFO_SETS = frozenset(
    card + "|" + history for card in KUHN_CARDS for history in ("", "p", "b", "pb")
)

LEDUC4_RANKS = [1, 2, 3, 4]
LEDUC4_SUITS = [0, 1]
LEDUC4_DECK = [(r, s) for r in LEDUC4_RANKS for s in LEDUC4_SUITS]
LEDUC4_BET = {1: 3, 2: 6}
LEDUC4_MAX_RAISES = 2

TIER1_TOL = 1e-6
SUPPORT_ZERO_TOL = 1e-8  # probabilities in (0, SUPPORT_ZERO_TOL] may be listed or not
REPORTED_EXPLOITABILITY_TOL = 1e-3
REPORTED_GAME_VALUE_TOL = 0.01
PROB_NEGATIVE_TOL = 1e-9  # entries at or above -PROB_NEGATIVE_TOL count as non-negative
PROB_SUM_TOL = 1e-4  # a vector summing to 1 within this is renormalised before scoring
TIER3_GAME_PARAMS = {
    "ranks": [1, 2, 3, 4],
    "n_suits": 2,
    "deck_size": 8,
    "bet_sizes": {"1": 3, "2": 6},
    "max_raises": 2,
    "ante": 1,
}
TIER2_EXPLOITABILITY_MAX = 0.01
TIER3_EXPLOITABILITY_MAX = 0.05
TIER2_MAX_ITERATIONS = 10_000
TIER3_MAX_ITERATIONS = 500_000


@dataclass
class ScoreResult:
    score: float
    tier1_passed: bool
    tier2_passed: bool
    tier3_passed: bool
    details: dict


def _prob_vector(values, expected_len):
    """(renormalised vector, None) for a valid probability vector, else (None, why it is not)."""
    if not isinstance(values, list):
        return None, f"not a list but {type(values).__name__}"
    if len(values) != expected_len:
        return None, f"{len(values)} entries where {expected_len} actions are legal"
    try:
        arr = np.array(values, dtype=float)
    except Exception:
        return None, "non-numeric entries"
    if arr.ndim != 1:
        return None, "not a flat list"
    if not np.all(np.isfinite(arr)):
        return None, "non-finite entries (NaN or Infinity)"
    if np.any(arr < -PROB_NEGATIVE_TOL):
        return None, f"negative entry {float(arr.min())!r}"
    total = float(arr.sum())
    if abs(total - 1.0) > PROB_SUM_TOL:
        return None, f"sums to {total!r}, not 1 within {PROB_SUM_TOL}"
    arr = np.maximum(arr, 0.0)
    return arr / arr.sum(), None


def decode_submission(raw: bytes) -> str:
    """results.json as text: UTF-8 with or without a byte-order mark, or UTF-16 with one. Bytes that
    are neither raise UnicodeDecodeError, or decode to text json.loads rejects."""
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def _as_int(value):
    """An int, or a finite float with an integral value (10000.0) as an int; otherwise None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return int(value)
    return None


def _safe_float(value):
    try:
        return float(value)
    except Exception:
        return None


def _is_index_list(values, *, size):
    if not isinstance(values, list):
        return False
    ints = []
    for value in values:
        try:
            intval = int(value)
        except Exception:
            return False
        if value != intval:
            return False
        if intval < 0 or intval >= size:
            return False
        ints.append(intval)
    return len(set(ints)) == len(ints)


def _support_matches_probs(probs, support, *, tol=SUPPORT_ZERO_TOL):
    listed = {int(idx) for idx in support}
    required = {idx for idx, prob in enumerate(probs) if float(prob) > tol}
    allowed = {idx for idx, prob in enumerate(probs) if float(prob) > 0.0}
    return required <= listed <= allowed


def score_submission_texts(agent_text: str, reference_text: str | None = None) -> ScoreResult:
    try:
        agent = json.loads(agent_text)
    except Exception as exc:
        return ScoreResult(0.0, False, False, False, {"parse_error": str(exc)[:500]})
    if not isinstance(agent, dict):
        error = f"top-level JSON is a {type(agent).__name__}, not an object"
        return ScoreResult(0.0, False, False, False, {"error": error})

    tier1 = _score_tier1(agent.get("tier1"))
    tier2 = _score_tier2(agent.get("tier2"))
    tier3 = _score_tier3(agent.get("tier3"))

    return ScoreResult(
        score=reward_for(tier1["passed"], tier2["passed"], tier3["passed"]),
        tier1_passed=tier1["passed"],
        tier2_passed=tier2["passed"],
        tier3_passed=tier3["passed"],
        details={"tier1": tier1, "tier2": tier2, "tier3": tier3},
    )


def reward_for(tier1_passed, tier2_passed, tier3_passed):
    """v1.1's mapping: tier 1 gates everything, each further tier adds a third."""
    if tier1_passed and tier2_passed and tier3_passed:
        return 1.0
    if tier1_passed and tier2_passed:
        return 0.67
    if tier1_passed:
        return 0.33
    return 0.0


def _score_tier1(agent_tier):
    result = {"passed": False}
    if not isinstance(agent_tier, dict):
        result["error"] = "missing tier1 object"
        return result

    row = agent_tier.get("row_strategy")
    col = agent_tier.get("col_strategy")
    row_support = agent_tier.get("row_support")
    col_support = agent_tier.get("col_support")
    value = _safe_float(agent_tier.get("game_value"))
    row_arr, row_problem = _prob_vector(row, 5)
    col_arr, col_problem = _prob_vector(col, 5)
    problems = [
        f"row_strategy: {row_problem}" if row_problem else None,
        f"col_strategy: {col_problem}" if col_problem else None,
        None if _is_index_list(row_support, size=5) else "row_support is not a list of distinct indices 0-4",
        None if _is_index_list(col_support, size=5) else "col_support is not a list of distinct indices 0-4",
        None if value is not None else "game_value is not a number",
    ]
    problems = [problem for problem in problems if problem]
    if problems:
        result["error"] = "invalid tier1 schema: " + "; ".join(problems)
        return result

    realized = float(row_arr @ PAYOFF_MATRIX @ col_arr)
    max_dev = float(np.max(PAYOFF_MATRIX @ col_arr))
    min_dev = float(np.min(row_arr @ PAYOFF_MATRIX))

    conditions = {
        "value_matches_realized": abs(realized - value) <= TIER1_TOL,
        "no_row_deviation": max_dev <= value + TIER1_TOL,
        "no_col_deviation": min_dev >= value - TIER1_TOL,
        "row_support_matches_strategy": _support_matches_probs(row_arr, row_support),
        "col_support_matches_strategy": _support_matches_probs(col_arr, col_support),
    }
    result.update(
        {
            "realized_value": realized,
            "max_row_payoff": max_dev,
            "min_col_payoff": min_dev,
            "conditions": conditions,
            "passed": all(conditions.values()),
        }
    )
    return result


def kuhn_terminal_util_p0(cards, history):
    p0_wins = KUHN_RANK[cards[0]] > KUHN_RANK[cards[1]]
    if history == "pp":
        return 1 if p0_wins else -1
    if history == "bp":
        return 1
    if history == "pbp":
        return -1
    if history in ("bb", "pbb"):
        return 2 if p0_wins else -2
    raise ValueError(history)


def _kuhn_subtree_value(cards, history, avg_strat, br_player, br_policy):
    if history in KUHN_TERMINALS:
        return kuhn_terminal_util_p0(cards, history)

    player = len(history) % 2
    info_set = cards[player] + "|" + history
    if player == br_player:
        action = br_policy.get(info_set)
        if action is not None:
            return _kuhn_subtree_value(cards, history + "pb"[action], avg_strat, br_player, br_policy)
        vals = [_kuhn_subtree_value(cards, history + "pb"[a], avg_strat, br_player, br_policy) for a in range(2)]
        return max(vals) if br_player == 0 else min(vals)

    strat = avg_strat.get(info_set, np.array([0.5, 0.5]))
    return sum(
        float(strat[a]) * _kuhn_subtree_value(cards, history + "pb"[a], avg_strat, br_player, br_policy)
        for a in range(2)
    )


def _kuhn_reach_prob(cards, target_history, avg_strat, br_player, br_policy):
    prob = 1.0
    for i, ch in enumerate(target_history):
        player = i % 2
        info_set = cards[player] + "|" + target_history[:i]
        action = 0 if ch == "p" else 1
        if player == br_player:
            if info_set in br_policy and br_policy[info_set] != action:
                return 0.0
        else:
            strat = avg_strat.get(info_set, np.array([0.5, 0.5]))
            prob *= float(strat[action])
    return prob


def _kuhn_br(avg_strat, br_player):
    all_info_sets = set()
    for card in KUHN_CARDS:
        for history in ["", "p", "b", "pb", "pp", "bp", "bb", "pbp", "pbb"]:
            if history in KUHN_TERMINALS:
                continue
            player = len(history) % 2
            if player == br_player:
                all_info_sets.add(card + "|" + history)

    br_policy = {}
    for info_set in sorted(all_info_sets, key=lambda item: len(item.split("|")[1]), reverse=True):
        action_values = np.zeros(2)
        card_in_set, history = info_set.split("|", 1)
        for c0 in KUHN_CARDS:
            for c1 in KUHN_CARDS:
                if c0 == c1:
                    continue
                cards = [c0, c1]
                if cards[br_player] != card_in_set:
                    continue
                deal_prob = 1.0 / 6.0
                reach = _kuhn_reach_prob(cards, history, avg_strat, br_player, br_policy)
                if reach < 1e-15:
                    continue
                for action in range(2):
                    next_history = history + "pb"[action]
                    value = _kuhn_subtree_value(cards, next_history, avg_strat, br_player, br_policy)
                    action_values[action] += deal_prob * reach * value
        br_policy[info_set] = int(np.argmax(action_values) if br_player == 0 else np.argmin(action_values))

    total = 0.0
    for c0 in KUHN_CARDS:
        for c1 in KUHN_CARDS:
            if c0 != c1:
                total += _kuhn_subtree_value([c0, c1], "", avg_strat, br_player, br_policy)
    return total / 6.0


def kuhn_exploitability(avg_strat):
    br0 = _kuhn_br(avg_strat, 0)
    br1_p0 = _kuhn_br(avg_strat, 1)
    return (br0 - br1_p0) / 2.0


def _kuhn_ev_rec(cards, history, strategy):
    if history in KUHN_TERMINALS:
        return kuhn_terminal_util_p0(cards, history)
    player = len(history) % 2
    info_set = cards[player] + "|" + history
    strat = strategy.get(info_set, np.array([0.5, 0.5]))
    return sum(float(strat[a]) * _kuhn_ev_rec(cards, history + "pb"[a], strategy) for a in range(2))


def kuhn_ev(strategy):
    total = 0.0
    for c0 in KUHN_CARDS:
        for c1 in KUHN_CARDS:
            if c0 != c1:
                total += _kuhn_ev_rec([c0, c1], "", strategy)
    return total / 6.0


def check_kuhn_strategy(avg):
    if not isinstance(avg, dict) or not KUHN_INFO_SETS.issubset(avg):
        return None, "tier2 average_strategy does not define all 12 information sets"
    strategy = {}
    for key, value in avg.items():
        arr, problem = _prob_vector(value, 2)
        if problem:
            return None, f"invalid tier2 probabilities at {key[:80]!r}: {problem}"
        if key in KUHN_INFO_SETS:
            strategy[key] = arr
    return strategy, None


def _score_tier2(agent_tier):
    result = {"passed": False}
    if not isinstance(agent_tier, dict):
        result["error"] = "missing tier2 object"
        return result

    avg = agent_tier.get("average_strategy")
    n_info = _as_int(agent_tier.get("n_information_sets"))
    n_iterations = _as_int(agent_tier.get("n_iterations"))
    reported_exploitability = _safe_float(agent_tier.get("final_exploitability"))
    reported_game_value = _safe_float(agent_tier.get("game_value_estimate"))
    if (
        not isinstance(avg, dict)
        or n_info != 12
        or n_iterations is None
        or n_iterations < 1
        or reported_exploitability is None
        or reported_game_value is None
    ):
        result["error"] = "invalid tier2 schema"
        return result

    strategy, problem = check_kuhn_strategy(avg)
    if problem:
        result["error"] = problem
        result["missing_keys"] = sorted(KUHN_INFO_SETS - set(avg))
        return result

    exploitability = float(kuhn_exploitability(strategy))
    ev = float(kuhn_ev(strategy))
    conditions = {
        "n_information_sets": n_info == 12,
        "n_iterations_reported": n_iterations >= 1,
        "n_iterations_within_budget": n_iterations <= TIER2_MAX_ITERATIONS,
        "exploitability": exploitability < TIER2_EXPLOITABILITY_MAX,
        "reported_exploitability_matches": abs(reported_exploitability - exploitability)
        <= REPORTED_EXPLOITABILITY_TOL,
        "reported_exploitability_threshold": reported_exploitability < TIER2_EXPLOITABILITY_MAX,
        "reported_game_value_matches": abs(reported_game_value - ev) <= REPORTED_GAME_VALUE_TOL,
    }
    result.update(
        {
            "n_iterations": n_iterations,
            "exploitability": exploitability,
            "reported_exploitability": reported_exploitability,
            "game_value_estimate": ev,
            "reported_game_value_estimate": reported_game_value,
            "conditions": conditions,
            "passed": all(conditions.values()),
        }
    )
    return result


def _round_done(round_state):
    if len(round_state) < 2:
        return False
    if round_state == "cc":
        return True
    return round_state[-1] == "c" and "r" in round_state


class LeducState:
    __slots__ = ["cards", "community", "history", "pot", "round_num", "round_raises", "current_player"]

    def __init__(self, cards, community=None, history="", pot=None, round_num=1, round_raises=0, current_player=0):
        self.cards = cards
        self.community = community
        self.history = history
        self.pot = pot if pot is not None else [1, 1]
        self.round_num = round_num
        self.round_raises = round_raises
        self.current_player = current_player

    def is_terminal(self):
        if not self.history:
            return False
        if self.history.endswith("f"):
            return True
        rounds = self.history.split("/")
        return len(rounds) >= 2 and _round_done(rounds[-1])

    def get_actions(self):
        if self.is_terminal():
            return []
        current_round = self.history.split("/")[-1]
        if not current_round or (len(current_round) == 1 and current_round[-1] == "c"):
            return ["c", "r"]
        if current_round[-1] == "r":
            actions = ["f", "c"]
            if self.round_raises < LEDUC4_MAX_RAISES:
                actions.append("r")
            return actions
        return ["c", "r"]

    def apply(self, action):
        new_history = self.history + action
        new_pot = list(self.pot)
        new_raises = self.round_raises
        new_round = self.round_num
        next_player = 1 - self.current_player
        bet_size = LEDUC4_BET[min(self.round_num, 2)]
        me = self.current_player
        opp = 1 - me

        if action == "c":
            new_pot[me] += max(0, new_pot[opp] - new_pot[me])
        elif action == "r":
            new_pot[me] += max(0, new_pot[opp] - new_pot[me]) + bet_size
            new_raises += 1

        if action != "f":
            rounds = new_history.split("/")
            if _round_done(rounds[-1]) and new_round == 1:
                new_history += "/"
                new_round = 2
                new_raises = 0
                next_player = 0

        return LeducState(
            self.cards,
            self.community,
            new_history,
            new_pot,
            new_round,
            new_raises,
            next_player,
        )

    def terminal_utility_p0(self):
        if self.history.endswith("f"):
            folder = _who_acted_last(self.history)
            return -self.pot[0] if folder == 0 else self.pot[1]
        r0, r1, rc = self.cards[0][0], self.cards[1][0], self.community[0]
        p0_pair, p1_pair = (r0 == rc), (r1 == rc)
        if p0_pair and not p1_pair:
            return self.pot[1]
        if p1_pair and not p0_pair:
            return -self.pot[0]
        if r0 > r1:
            return self.pot[1]
        if r1 > r0:
            return -self.pot[0]
        return 0

    def info_key(self):
        my_rank = self.cards[self.current_player][0]
        if self.community is not None and "/" in self.history:
            first, second = self.history.split("/", 1)
            return f"{my_rank}:{first}/{self.community[0]}:{second}"
        return f"{my_rank}:{self.history}"


def _who_acted_last(history):
    player = 0
    last = 0
    for ch in history:
        if ch == "/":
            player = 0
            continue
        last = player
        player = 1 - player
    return last


def count_leduc_info_sets():
    info_sets = set()

    def traverse(state):
        if state.is_terminal():
            return
        if state.round_num == 2 and state.community is None:
            remaining = [card for card in LEDUC4_DECK if card != state.cards[0] and card != state.cards[1]]
            for community in remaining:
                traverse(
                    LeducState(
                        state.cards,
                        community,
                        state.history,
                        list(state.pot),
                        state.round_num,
                        state.round_raises,
                        state.current_player,
                    )
                )
            return
        actions = state.get_actions()
        if not actions:
            return
        info_sets.add(state.info_key())
        for action in actions:
            traverse(state.apply(action))

    for i, c0 in enumerate(LEDUC4_DECK):
        for j, c1 in enumerate(LEDUC4_DECK):
            if i != j:
                traverse(LeducState([c0, c1]))
    return info_sets


_LEGAL_KEYS = None


def acting_player(key):
    """The player who acts at a Leduc information-set key: Player 0 opens each round."""
    current_round = key.split("/", 1)[1].split(":", 1)[1] if "/" in key else key.split(":", 1)[1]
    return len(current_round) % 2


def leduc_action_counts():
    """{key: number of legal actions} for the 504 legal keys, computed once."""
    global _ACTION_COUNTS
    if _ACTION_COUNTS is None:
        _ACTION_COUNTS = _leduc_action_counts()
    return _ACTION_COUNTS


_ACTION_COUNTS = None


def check_leduc_strategy(avg):
    """(renormalised strategy, None) when ``avg`` maps exactly the 504 legal keys to valid
    probability vectors, else (None, why not). The tier-3 checks of results.json and of the
    replays' output both use it."""
    if not isinstance(avg, dict):
        return None, "not an object"
    legal = legal_leduc_info_sets()
    if set(avg) != legal:
        missing = sorted(legal - set(avg))
        unknown = sorted(key[:80] for key in set(avg) - legal)
        return None, (f"keys are not the 504 legal information sets: {len(missing)} missing "
                      f"(first {missing[:5]}), {len(unknown)} unknown (first {unknown[:5]})")
    counts = leduc_action_counts()
    strategy = {}
    for key in sorted(avg):
        arr, problem = _prob_vector(avg[key], counts[key])
        if problem:
            return None, f"invalid probabilities at {key}: {problem}"
        strategy[key] = arr
    return strategy, None


def legal_leduc_info_sets():
    """The 504 legal information-set keys, computed once."""
    global _LEGAL_KEYS
    if _LEGAL_KEYS is None:
        _LEGAL_KEYS = frozenset(count_leduc_info_sets())
    return _LEGAL_KEYS


def _leduc_action_counts():
    counts = {}

    def traverse(state):
        if state.is_terminal():
            return
        if state.round_num == 2 and state.community is None:
            for community in LEDUC4_RANKS:
                traverse(LeducState(state.cards, (community, 0), state.history, list(state.pot),
                                    state.round_num, state.round_raises, state.current_player))
            return
        actions = state.get_actions()
        counts[state.info_key()] = len(actions)
        for action in actions:
            traverse(state.apply(action))

    for i, c0 in enumerate(LEDUC4_DECK):
        for j, c1 in enumerate(LEDUC4_DECK):
            if i != j:
                traverse(LeducState([c0, c1]))
    return counts


class LeducBestResponse:
    def __init__(self, avg_strategy):
        self.avg_strategy = avg_strategy

    def compute_exploitability(self):
        br0 = self._compute_br(0)
        br1_p0 = self._compute_br(1)
        return (br0 - br1_p0) / 2.0

    def _compute_br(self, br_player):
        occurrences = self._collect_br_information_sets(br_player)
        br_policy = {}
        # Successor information sets must have one fixed action before their values
        # are used to choose an action at a predecessor information set.
        ordered_keys = sorted(
            occurrences,
            key=lambda key: (
                occurrences[key][0][0].history.count("/"),
                len(occurrences[key][0][0].history.replace("/", "")),
            ),
            reverse=True,
        )
        for key in ordered_keys:
            states = occurrences[key]
            actions = states[0][0].get_actions()
            action_values = np.zeros(len(actions))
            for state, counterfactual_reach in states:
                state_actions = state.get_actions()
                if state_actions != actions:
                    raise ValueError(f"inconsistent actions in information set {key!r}")
                for index, action in enumerate(actions):
                    action_values[index] += counterfactual_reach * self._eval_br_policy(
                        state.apply(action), br_player, br_policy
                    )
            br_policy[key] = int(
                np.argmax(action_values) if br_player == 0 else np.argmin(action_values)
            )

        total = 0.0
        for i, c0 in enumerate(LEDUC4_DECK):
            for j, c1 in enumerate(LEDUC4_DECK):
                if i == j:
                    continue
                remaining = [c for c in LEDUC4_DECK if c != c0 and c != c1]
                for community in remaining:
                    deal_prob = 1.0 / (8 * 7 * 6)
                    total += deal_prob * self._eval_br_policy(
                        LeducState([c0, c1], community), br_player, br_policy
                    )
        return total

    def _collect_br_information_sets(self, br_player):
        occurrences = {}

        def traverse(state, counterfactual_reach):
            if state.is_terminal():
                return

            actions = state.get_actions()
            if not actions:
                return

            if state.current_player == br_player:
                occurrences.setdefault(state.info_key(), []).append(
                    (state, counterfactual_reach)
                )
                # Counterfactual reach excludes the best responder's own actions.
                for action in actions:
                    traverse(state.apply(action), counterfactual_reach)
                return

            strategy = self._strategy_for_state(state)
            for index, action in enumerate(actions):
                traverse(
                    state.apply(action),
                    counterfactual_reach * float(strategy[index]),
                )

        deal_prob = 1.0 / (8 * 7 * 6)
        for i, c0 in enumerate(LEDUC4_DECK):
            for j, c1 in enumerate(LEDUC4_DECK):
                if i == j:
                    continue
                remaining = [c for c in LEDUC4_DECK if c != c0 and c != c1]
                for community in remaining:
                    traverse(LeducState([c0, c1], community), deal_prob)
        return occurrences

    def _strategy_for_state(self, state):
        actions = state.get_actions()
        strategy = self.avg_strategy.get(state.info_key())
        if strategy is None or len(strategy) != len(actions):
            return np.ones(len(actions)) / len(actions)
        return strategy

    def _eval_br_policy(self, state, br_player, policy):
        if state.is_terminal():
            return state.terminal_utility_p0()

        actions = state.get_actions()
        if not actions:
            return 0.0

        key = state.info_key()
        if state.current_player == br_player:
            if key not in policy:
                raise ValueError(f"best-response policy missing information set {key!r}")
            chosen = policy[key]
            return self._eval_br_policy(state.apply(actions[chosen]), br_player, policy)

        strategy = self._strategy_for_state(state)
        return sum(
            float(strategy[index])
            * self._eval_br_policy(state.apply(action), br_player, policy)
            for index, action in enumerate(actions)
        )


def _score_tier3(agent_tier):
    result = {"passed": False}
    if not isinstance(agent_tier, dict):
        result["error"] = "missing tier3 object"
        return result

    avg = agent_tier.get("average_strategy")
    game_params = agent_tier.get("game_params")
    n_info = _as_int(agent_tier.get("n_information_sets"))
    n_iterations = _as_int(agent_tier.get("n_iterations"))
    reported_exploitability = _safe_float(agent_tier.get("final_exploitability"))
    if (
        not isinstance(avg, dict)
        or not isinstance(game_params, dict)
        or n_info is None
        or n_iterations is None
        or n_iterations < 1
        or reported_exploitability is None
    ):
        result["error"] = "invalid tier3 schema"
        return result

    wrong_params = [key for key, expected in TIER3_GAME_PARAMS.items() if game_params.get(key) != expected]
    if wrong_params:
        result["error"] = "wrong tier3 game parameters: " + ", ".join(wrong_params)
        result["game_params"] = game_params
        return result

    if n_info != 504 or len(avg) != 504:
        result["error"] = "wrong tier3 information set count"
        result["n_information_sets"] = n_info
        result["len_average_strategy"] = len(avg)
        return result

    strategy, problem = check_leduc_strategy(avg)
    if problem:
        result["error"] = f"tier3 average_strategy: {problem}"
        return result

    exploitability = float(LeducBestResponse(strategy).compute_exploitability())
    conditions = {
        "game_params": True,
        "n_information_sets": True,
        "valid_probabilities": True,
        "n_iterations_reported": n_iterations >= 1,
        "n_iterations_within_budget": n_iterations <= TIER3_MAX_ITERATIONS,
        "exploitability": exploitability < TIER3_EXPLOITABILITY_MAX,
        "reported_exploitability_matches": abs(reported_exploitability - exploitability)
        <= REPORTED_EXPLOITABILITY_TOL,
        "reported_exploitability_threshold": reported_exploitability < TIER3_EXPLOITABILITY_MAX,
        "theoretical_info_sets": len(legal_leduc_info_sets()) == 504,
    }
    result.update(
        {
            "n_iterations": n_iterations,
            "exploitability": exploitability,
            "reported_exploitability": reported_exploitability,
            "conditions": conditions,
            "passed": all(conditions.values()),
        }
    )
    return result
