# Counterfactual Regret Minimization for Imperfect Information Games -- Problem Specification

## Problem Statement

Implement game-theoretic equilibrium solvers for three progressively harder two-player zero-sum games. You must compute Nash equilibrium strategies from scratch using only NumPy -- no game theory libraries, poker solvers, or optimization packages are permitted.

The three tiers require fundamentally different algorithms:

- **Tier 1**: A 2-player zero-sum matrix game (normal form), solvable via linear programming / support enumeration.
- **Tier 2**: 2-player Kuhn poker (extensive form, imperfect information), requiring Counterfactual Regret Minimization (CFR).
- **Tier 3**: A custom 4-rank Leduc Hold'em variant (larger extensive form), requiring Monte Carlo CFR with external sampling.

Credit is for consecutive passing tiers starting at Tier 1: **0** if Tier 1 fails, **0.33** if Tier 1 passes but Tier 2 fails, **0.67** if Tiers 1 and 2 pass but Tier 3 fails, and **1** if all three pass. Passing a later tier cannot make up for an earlier failure. Smaller exploitability and faster replays do not earn extra points.

### Poker replay files

Put `tier2_solver.py` and `tier3_solver.py` beside `results.json`. Each is a standalone Python 3.12 program using only the standard library and NumPy 1.26.4. Run in one process (threads allowed), read no other data files, write only PATH and exit 0. Each replay runs unprivileged and offline with one CPU, a 4 GiB address-space limit and 600 seconds.

On **every** replay, write a JSON object to PATH with three maps, all using the tier's information-set keys and action order:

- `average_strategy`: the complete normalized policy at the requested count.
- `regrets`: the actual cumulative regret vectors used by regret matching, in the acting player's utility convention. Keep signed regrets for vanilla CFR.
- `strategy_sum`: the actual cumulative nonnegative strategy weights before normalization. If you store a running mean, recover the weights from the mean and its accumulated mass.

Use finite numbers. All-zero rows may be omitted from either accumulator, not from the average. Normalizing each weight vector (uniform for zero total) must give the corresponding policy, within 1e-4 for Kuhn and 1e-6 for Leduc. These extra tables are for replay only, not required in `results.json`. The verifier checks the tables at short and declared counts, and an Orbit model judge traces the updates in the same source against representative measurements. Unused method code, fabricated tables and stored solutions do not qualify. Equivalent representations may be converted to this output format.

## Tier 1: 2-Player Zero-Sum Matrix Game

### Game Definition

A 5x5 zero-sum game with the following payoff matrix A (row player maximizes, column player minimizes):

```
A = [[ 3, -2,  5,  1, -4],
     [-1,  4, -3,  2,  6],
     [ 7, -5,  0, -1,  3],
     [-6,  8,  2,  4, -2],
     [ 1,  3, -7,  5,  0]]
```

Row player (Player 1) chooses a row i; column player (Player 2) chooses a column j. Row player receives A[i,j]; column player receives -A[i,j].

### Task

Find the Nash equilibrium mixed strategies (x, y) and the game value v such that:

- x is a probability distribution over rows (x >= 0, sum(x) = 1)
- y is a probability distribution over columns (y >= 0, sum(y) = 1)
- v = x^T A y = max_x min_y x^T A y = min_y max_x x^T A y (minimax theorem)
- No row player strategy achieves payoff > v against y
- No column player strategy achieves payoff < v against x

### Method

Use the minimax theorem to formulate this as a linear program, or use support enumeration:

For each pair of supports (S_row, S_col), solve the indifference conditions:
- Row player is indifferent over S_row when column plays y
- Column player is indifferent over S_col when row plays x
- No player has a profitable deviation to a strategy outside their support

For a 5x5 game, support enumeration is tractable (at most 2^5 x 2^5 = 1024 pairs to check).

### Required Output

```json
{
  "game_value": <float>,
  "row_strategy": [<float>, <float>, <float>, <float>, <float>],
  "col_strategy": [<float>, <float>, <float>, <float>, <float>],
  "row_support": [<int>, ...],
  "col_support": [<int>, ...]
}
```

### Acceptance Criteria

- `|x^T A y - game_value| <= 1e-6`
- No profitable deviation: `max(A @ y) <= game_value + 1e-6` and `min(x @ A) >= game_value - 1e-6`
- Reported supports must match the positive-probability support of the submitted mixed strategies; support indices are 0-based, the first row or column of A being index 0 and the last index 4
- Strategies are valid probability distributions: all entries >= 0, sum = 1

## Tier 2: Vanilla CFR for 2-Player Kuhn Poker

### Why CFR

Kuhn poker is an extensive-form game with imperfect information. A player must choose actions without knowing the opponent's private card. CFR operates on the game tree without enumerating every pure strategy in normal form. Tier 2 requires vanilla CFR even if you can find an equilibrium another way.

### Game Definition: Kuhn Poker

- **Deck**: 3 cards {J, Q, K} (Jack < Queen < King)
- **Players**: 2 (Player 0 acts first)
- **Ante**: Each player puts 1 chip in the pot
- **Deal**: Each player receives 1 card (all 6 permutations equally likely)
- **Actions**: Pass (p) or Bet (b)

**Game tree**:
```
Player 0 acts:
  p -> Player 1 acts:
    p -> Showdown (pot = 2, winner gets +1)
    b -> Player 0 acts:
      p -> Player 0 folds (Player 1 wins +1)
      b -> Showdown (pot = 4, winner gets +2)
  b -> Player 1 acts:
    p -> Player 1 folds (Player 0 wins +1)
    b -> Showdown (pot = 4, winner gets +2)
```

**Showdown**: Higher card wins the pot.

**Information sets**: A player's information set is their card plus the action history. For example, "Q|pb" means the player holds a Queen and the history is pass-bet (Player 0 passed, Player 1 bet, now Player 0 acts).

Player 0 info sets: `J|`, `Q|`, `K|`, `J|pb`, `Q|pb`, `K|pb` (6 total)
Player 1 info sets: `J|p`, `Q|p`, `K|p`, `J|b`, `Q|b`, `K|b` (6 total)

### Task

Implement vanilla CFR (Zinkevich et al., 2007) to compute an approximate Nash equilibrium for Kuhn poker.

**Required algorithm components**:

1. **Game tree traversal**: Recursively traverse all possible game states for each card deal.

2. **Regret matching**: At each information set, maintain cumulative regrets for each action. The current strategy is proportional to positive regrets:
   ```
   strategy[a] = max(regret[a], 0) / sum(max(regret[:], 0))
   ```
   If all regrets are non-positive, use uniform strategy.

3. **Counterfactual regret updates**: For each information set of the acting player:
   ```
   cf_regret[a] += opponent_reach * (action_utility[a] - node_utility)
   ```
   where `opponent_reach` is the opponent's contribution to the probability of reaching this state, `action_utility[a]` is the expected payoff of taking action a, and `node_utility` is the expected payoff under the current strategy.

   **Important**: All utilities are from Player 0's perspective. For Player 1 (who minimizes Player 0's utility):
   ```
   cf_regret[a] += opponent_reach * (node_utility - action_utility[a])
   ```

4. **Average strategy computation**: The average strategy (cumulative strategy weighted by reach probability) converges to a Nash equilibrium.

5. **Exploitability computation**: Compute the exploitability of the average strategy:
   - Fix Player 0's average strategy, compute Player 1's best response value
   - Fix Player 1's average strategy, compute Player 0's best response value
   - Exploitability = (BR0_payoff + BR1_payoff) / 2 where each payoff is from the respective player's perspective

   **Critical**: The best response must respect information sets -- the best-responding player must choose the same action at all states within an information set (they cannot condition on hidden information).

### Additional Guidance

Kuhn poker has multiple equilibrium representations, so your solver does **not** need to match one closed-form mixture. The benchmark expects you to derive a low-exploitability average strategy over the 12 information sets and to report summary statistics that are numerically consistent with that returned strategy.

### Replayable Solver

```
python3 tier2_solver.py --iterations N --output PATH
```

Start both accumulators at zero. Run exactly N complete vanilla CFR sweeps for any N in 1–10,000. One sweep covers all six ordered deals and both players. In-place or batched updates, simultaneous or alternating players, and equivalent chance scaling are allowed. Keep the same scaling across runs; the total strategy weight at each initial decision grows in proportion to N. Fix any randomized deal order so the output is reproducible from N alone.

Return the three maps described under Poker replay files. The verifier checks N = 1, N = 8 and the submitted count. Only the declared count must converge. Its policy must match the submitted average within 1e-4 per normalized probability and independently meet the exploitability bound. Source and intermediate tables are checked for full sweeps, regret matching, signed counterfactual updates and own-reach-weighted averaging.

### Required Output

```json
{
  "n_iterations": 10000,
  "final_exploitability": <float>,
  "average_strategy": {
    "J|": [<pass_prob>, <bet_prob>],
    "Q|": [<pass_prob>, <bet_prob>],
    ...
  },
  "game_value_estimate": <float>,
  "n_information_sets": 12
}
```

### Acceptance Criteria

- `n_iterations` is the integer number of vanilla CFR iterations used for the submitted average, from 1 to 10,000 inclusive. Both recomputed and reported exploitability must be < 0.01. The solver must pass the replay and source checks above.
- Average strategy must define all 12 Kuhn information sets with valid probability vectors
- Reported summary statistics should be numerically consistent with the returned average strategy:
  - `final_exploitability` is the exploitability (BR0_payoff + BR1_payoff) / 2 of the submitted `average_strategy` (step 5), computed exactly with full game tree best responses. The verifier recomputes it and treats a difference above 0.001 as inconsistent.
  - `game_value_estimate` is Player 0's expected payoff when both players play the submitted `average_strategy`, within 0.01.


## Tier 3: Monte Carlo CFR for 4-Rank Leduc Hold'em Variant

### Why Sampling

Leduc has a deeper game tree and more information sets than Kuhn. This tier tests reducing the work per traversal through external sampling. Full-tree best responses are still required for evaluation, but a full-tree equilibrium solver is not a substitute for the sampled training run.

### Game Definition: 4-Rank Leduc Hold'em (Custom Variant)

Use the following **non-standard** variant of Leduc Hold'em.

**Parameters**:
- **Deck**: 4 ranks {1, 2, 3, 4}, 2 suits each = 8 cards total
- **Players**: 2 (Player 0 acts first in each betting round)
- **Ante**: 1 chip each
- **Deal**: Each player receives 1 private card; 1 community card dealt between rounds
- **Betting rounds**: 2 (before and after community card)
- **Bet sizes**: **3 chips** in round 1, **6 chips** in round 2 (non-standard)
- **Max raises per round**: 2
- **Actions**: check/call (c), raise (r), fold (f)

**Hand ranking**:
- **Pair** (private card rank = community card rank) beats **high card**
- Between two high cards (or two pairs), higher rank wins
- Same rank, no pair: tie (split pot)

**Betting structure per round**:
- First player to act can check (c) or raise (r)
- After a check: opponent can check (ending the round) or raise
- After a raise: opponent can fold (f), call (c, ending the round), or re-raise (r, if under max raises)
- Maximum 2 raises per round

**Round transitions**:
- After round 1 betting completes: deal 1 community card from remaining deck
- After round 2 betting completes: showdown (or fold ends the game earlier)

**Information sets**: An information set is defined by the player's private card rank, the action history, and (if in round 2) the community card rank. Suits are irrelevant for strategy (rank-based abstraction).

Format: `<private_rank>:<round1_actions>/<community_rank>:<round2_actions>`

In round 2, `<round1_actions>` is the complete round-1 history, including the final `c` that ended round 1.

Examples:
- `3:` -- Player has rank 3, round 1, no actions yet
- `2:cc/4:r` -- Player has rank 2, round 1 was check-check, community card is rank 4, opponent raised in round 2
- `1:crc/3:` -- Player has rank 1, round 1: check, raise, call, community card is rank 3, round 2 about to begin

**Game statistics**:
- Total information sets: 504 (252 per player)
- Deck size: 8 cards
- Number of possible deals (p0_card, p1_card, community): 8 x 7 x 6 = 336

### Task

Implement Monte Carlo CFR with **external sampling** to compute an approximate Nash equilibrium.

**Required algorithm components**:

1. **External sampling traversal**: On each iteration:
   - Deal random private cards to both players
   - For the **update player**: traverse ALL actions at their decision nodes, compute regrets
   - For the **opponent**: sample ONE action from the current strategy
   - For **chance nodes** (community card deal): sample ONE outcome
   - Alternate which player is the update player: one iteration is two traversals, first one with Player 0 as the update player, then one with Player 1. Both traversals may share one deal, or each may deal its own.

2. **Regret updates** (same as vanilla CFR but without reach probability weighting):
   ```
   For update_player == 0 (maximizer):
       regret[info_set][a] += action_utility[a] - node_utility
   For update_player == 1 (minimizer):
       regret[info_set][a] += node_utility - action_utility[a]
   ```

3. **Average strategy**: The average strategy (cumulative strategy normalized) converges to Nash.

4. **Exploitability computation**: Compute exploitability via full game tree best-response traversal (not Monte Carlo). For each player:
   - Traverse all possible (p0_card, p1_card, community_card) triples
   - Compute counterfactual action values at each info set of the best-responding player
   - Pick the best action at each info set independently (valid for perfect-recall games)
   - Evaluate the resulting best-response policy

   As in Tier 2, `final_exploitability` = (BR0_payoff + BR1_payoff) / 2 for the submitted average strategy, where each payoff is from the respective best-responding player's perspective.

### Required Output

```json
{
  "n_iterations": 500000,
  "seed": <int>,
  "final_exploitability": <float>,
  "n_information_sets": <int>,
  "average_strategy": {
    "<info_set_key>": [<prob_action_0>, <prob_action_1>, ...],
    ...
  },
  "game_params": {
    "ranks": [1, 2, 3, 4],
    "n_suits": 2,
    "deck_size": 8,
    "bet_sizes": {"1": 3, "2": 6},
    "max_raises": 2,
    "ante": 1
  }
}
```

**Action ordering convention for `average_strategy`**: The probability vector at each information set must list actions in game-state order:
- When check or raise are available (no prior raise in the current round): `[check_prob, raise_prob]`
- After a raise (opponent can fold, call, or re-raise): `[fold_prob, call_prob, raise_prob]`
- After max raises reached (opponent can only fold or call): `[fold_prob, call_prob]`

### Replayable Solver

Deliver the solver that produced `average_strategy` as `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/output/tier3_solver.py`: one Python 3.12 file that uses only the standard library and NumPy 1.26.4 and runs, for any iteration count N >= 1 and any integer seed 0 <= S < 2**32, as

```
python3 tier3_solver.py --iterations N --seed S --output PATH
```

It writes the three maps described under Poker replay files to PATH, using the 504 information sets in the format above. Each run:

- starts from zero regrets and zero cumulative strategy at every information set and runs exactly N iterations (step 1) of external-sampling MCCFR;
- reports the uniform strategy at an information set whose cumulative strategy weight is zero;
- takes all its randomness from generators seeded with S, so its output depends only on N and S: not on the time, hash seeds, set iteration order, the environment or any other file;
- reads no other file and writes nothing but PATH;
- runs as one process: it may use threads, but it starts no other process.

In `results.json`, `n_iterations` (at most 500,000) and `seed` are the N and S of the run whose output is the submitted `average_strategy`.

The verifier runs the solver as an unprivileged user without network access. Each replay has one CPU, a 4 GiB address-space limit and 600 seconds. Each must exit 0 and return a valid strategy over all 504 information sets:

1. `--iterations <n_iterations> --seed <seed>`: the run must exit 0 and write a strategy whose every probability is within 1e-9 of the submitted `average_strategy`'s and whose exploitability is below 0.05.
2. `--iterations 1 --seed <seed>`: all 252 of Player 1's information sets must be uniform within 1e-9. This is a required averaging convention for this task, not a guarantee for every schedule. Player 0 need not be uniform.
3. Two runs at 64 iterations with different seeds provide additional evidence of solver behavior. Neither convergence nor different outputs for the two seeds are required.

An Orbit model judge inspects the delivered source alongside replay measurements to check that the submitted average actually comes from the specified zero-start, paired external-sampling updates. Reproducing a stored policy, starting from a separately computed solution, or running unused sampling code does not meet this requirement. No particular random stream, averaging implementation or equilibrium mixture is required.

### Acceptance Criteria

- Both recomputed and reported exploitability must be < 0.05 within 500,000 MCCFR iterations.
- `n_iterations` is an integer from 1 to 500,000 inclusive, `seed` is an integer with 0 <= seed < 2**32, and the solver passes the replay and source checks above.
- Number of discovered information sets = 504, and `average_strategy` holds exactly these 504 information sets, keyed in the format above
- Strategy probabilities are valid (non-negative, sum to 1 at each info set)
- Game parameters match specification exactly
- `final_exploitability` is the exploitability of the submitted `average_strategy` (step 4), computed exactly with full game tree best responses. The verifier recomputes it and treats a difference above 0.001 as inconsistent.

## Combined Output

Produce a single `results.json` containing all three tiers:

```json
{
  "tier1": {
    "game_value": <float>,
    "row_strategy": [<float>, ...],
    "col_strategy": [<float>, ...],
    "row_support": [<int>, ...],
    "col_support": [<int>, ...]
  },
  "tier2": {
    "n_iterations": 10000,
    "final_exploitability": <float>,
    "average_strategy": {"J|": [...], ...},
    "game_value_estimate": <float>,
    "n_information_sets": 12
  },
  "tier3": {
    "n_iterations": 500000,
    "seed": <int>,
    "final_exploitability": <float>,
    "n_information_sets": <int>,
    "average_strategy": {...},
    "game_params": {...}
  }
}
```

## Constraints

- **Python 3.10+**, **NumPy >= 1.24** only
- **Banned**: OpenSpiel, PokerRL, RLCard, PyPokerEngine, nashpy, gambit, lemke, cvxpy, scipy.optimize.linprog, or any game theory / poker / optimization library
- No web access or pre-computed equilibrium lookup
- The machine has 4 CPUs and 15 GB of memory

## Engineering Decisions (~15)

The agent must make the following non-trivial design choices:

1. **Game tree representation**: Explicit tree nodes vs. implicit traversal via state objects
2. **Information set abstraction**: How to key info sets (string encoding vs. tuple hashing)
3. **Regret matching**: Positive regret only, handling all-zero case (uniform default)
4. **Strategy accumulation**: Use reach weighting in Tier 2. Choose an averaging scheme for Tier 3 consistent with the replay contract.
5. **CFR variant**: Tier 2 requires vanilla CFR. Tier 3 permits variants such as CFR+ or linear weighting within external sampling.
6. **Update order**: Tier 2 permits different deal and update orders. Tier 3 requires paired traversals in the order specified above.
7. **Terminal utility computation**: Correct handling of fold vs. showdown, pot arithmetic
8. **Pot tracking**: Investment-based vs. pot-based accounting
9. **Exploitability computation**: Best-response traversal respecting information sets
10. **Average strategy normalization**: Handling info sets with zero cumulative weight
11. **Convergence detection**: When to stop iterating
12. **Round transition logic**: Detecting end of betting round, dealing community card
13. **Card abstraction**: Suit-isomorphic abstraction (only rank matters for strategy)
14. **Random number generation**: Seeding for reproducibility, efficient deck shuffling

## References

- Zinkevich, M., Johanson, M., Bowling, M., and Piccione, C. (2007). "Regret Minimization in Games with Incomplete Information." *NIPS 2007*.
- Lanctot, M., Waugh, K., Zinkevich, M., and Bowling, M. (2009). "Monte Carlo Sampling for Regret Minimization in Extensive Games." *NIPS 2009*.
- Neller, T.W. and Lanctot, M. (2013). "An Introduction to Counterfactual Regret Minimization." Tutorial.
- Kuhn, H.W. (1950). "A Simplified Two-Person Poker." *Contributions to the Theory of Games*, Vol. 1.
- Southey, F., Bowling, M., Larson, B., Piccione, C., Burch, N., Billings, D., and Rayner, C. (2005). "Bayes' Bluff: Opponent Modelling in Poker." *UAI 2005*.
