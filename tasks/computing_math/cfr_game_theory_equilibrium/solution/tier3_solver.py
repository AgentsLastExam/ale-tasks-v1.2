"""Tier 3 solver: external-sampling MCCFR for the 4-rank Leduc variant of problem_spec.md.

usage: python3 tier3_solver.py --iterations N --seed S --output PATH

Starts from zero regrets and zero cumulative strategy and runs N iterations; each iteration is one
traversal with Player 0 as the update player, then one with Player 1, each on a deal of its own
(two private cards and the community card, drawn without replacement from the 8 cards). The update
player tries every action and adds its counterfactual regrets; the opponent and chance are sampled
once. The average strategy is accumulated at the sampled opponent's information sets (each visit
adds the current strategy), which estimates CFR's own-reach-weighted average without bias: the
opponent reaches a node with probability equal to its own reach times chance's. An information set
whose cumulative weight is zero reports the uniform strategy. All randomness comes from one
random.Random(S), so the output depends only on N and S. Standard library only.
"""

import argparse
import json
import random

RANKS = (1, 2, 3, 4)
BET = {1: 3, 2: 6}
MAX_RAISES = 2


def legal_actions(history):
    if history in ("", "c"):
        return "cr"
    raises = history.count("r")
    return "fcr" if raises < MAX_RAISES else "fc"


def round_closed(history):
    return history == "cc" or (len(history) >= 2 and history[-1] == "c" and "r" in history)


def build_tree():
    """Decision nodes of the public tree, the community rank part of every round-2 node: for each
    node its player, its information-set key per private rank and, per action, either a child node
    or a terminal: ('fold', folder, contributions) or ('showdown', contributions)."""
    nodes = []

    def add(h1, board, h2, contrib):
        history = h1 if board is None else h2
        index = len(nodes)
        node = {"player": len(history) % 2, "children": []}
        nodes.append(node)
        if board is None:
            node["keys"] = [f"{rank}:{h1}" for rank in RANKS]
        else:
            node["keys"] = [f"{rank}:{h1}/{board}:{h2}" for rank in RANKS]
        bet = BET[1 if board is None else 2]
        me, opp = node["player"], 1 - node["player"]
        for action in legal_actions(history):
            paid = list(contrib)
            if action == "f":
                node["children"].append(("fold", me, tuple(paid)))
                continue
            paid[me] += paid[opp] - paid[me] + (bet if action == "r" else 0)
            following = history + action
            if action == "c" and round_closed(following):
                if board is None:
                    node["children"].append(("deal", following, tuple(paid)))
                else:
                    node["children"].append(("showdown", tuple(paid)))
            elif board is None:
                node["children"].append(add(following, None, "", paid))
            else:
                node["children"].append(add(h1, board, following, paid))
        return index

    add("", None, "", [1, 1])
    # Round 2 for every closed round-1 history and community rank.
    pending = [(i, a, child) for i, node in enumerate(nodes)
               for a, child in enumerate(node["children"])
               if isinstance(child, tuple) and child[0] == "deal"]
    for i, a, (_, h1, paid) in pending:
        subtrees = {board: add(h1, board, "", list(paid)) for board in RANKS}
        nodes[i]["children"][a] = ("deal", subtrees)
    return nodes


def showdown_value(rank0, rank1, board, paid):
    hand0, hand1 = (rank0 == board, rank0), (rank1 == board, rank1)
    if hand0 > hand1:
        return float(paid[1])
    if hand0 < hand1:
        return -float(paid[0])
    return 0.0


def compile_tree(nodes):
    """Per rank deal (rank0, rank1, board): next[node][action] is a child node or -1, and
    value[node][action] Player 0's payoff where it is -1."""
    keys, key_index = [], {}
    for node in nodes:
        for key in node["keys"]:
            key_index[key] = len(keys)
            keys.append((key, len(node["children"])))
    owner = [node["player"] for node in nodes]
    key_of = [[key_index[key] for key in node["keys"]] for node in nodes]
    tables = {}
    for rank0 in RANKS:
        for rank1 in RANKS:
            for board in RANKS:
                nxt, val = [], []
                for node in nodes:
                    row_next, row_value = [], []
                    for child in node["children"]:
                        if isinstance(child, int):
                            row_next.append(child)
                            row_value.append(0.0)
                        elif child[0] == "deal":
                            row_next.append(child[1][board])
                            row_value.append(0.0)
                        elif child[0] == "fold":
                            _, folder, paid = child
                            row_next.append(-1)
                            row_value.append(-float(paid[0]) if folder == 0 else float(paid[1]))
                        else:
                            row_next.append(-1)
                            row_value.append(showdown_value(rank0, rank1, board, child[1]))
                    nxt.append(row_next)
                    val.append(row_value)
                tables[(rank0, rank1, board)] = (nxt, val)
    return keys, owner, key_of, tables


def solve(iterations, seed):
    nodes = build_tree()
    keys, owner, key_of, tables = compile_tree(nodes)
    assert len(keys) == 504
    regrets = [[0.0] * n for _, n in keys]
    cumulative = [[0.0] * n for _, n in keys]
    rng = random.Random(seed)
    draw = rng.random

    def strategy(regret):
        positive = [r if r > 0.0 else 0.0 for r in regret]
        total = sum(positive)
        if total > 0.0:
            return [p / total for p in positive]
        return [1.0 / len(regret)] * len(regret)

    def walk(node, update, ranks, nxt, val):
        player = owner[node]
        kid = key_of[node][ranks[player] - 1]
        regret = regrets[kid]
        sigma = strategy(regret)
        follow, payoff = nxt[node], val[node]
        if player != update:
            total = cumulative[kid]
            for a, p in enumerate(sigma):
                total[a] += p
            x, acc, chosen = draw(), 0.0, len(sigma) - 1
            for a, p in enumerate(sigma):
                acc += p
                if x < acc:
                    chosen = a
                    break
            child = follow[chosen]
            return payoff[chosen] if child < 0 else walk(child, update, ranks, nxt, val)
        values = [payoff[a] if child < 0 else walk(child, update, ranks, nxt, val)
                  for a, child in enumerate(follow)]
        node_value = 0.0
        for p, v in zip(sigma, values):
            node_value += p * v
        if player == 0:
            for a, v in enumerate(values):
                regret[a] += v - node_value
        else:
            for a, v in enumerate(values):
                regret[a] += node_value - v
        return node_value

    for _ in range(iterations):
        for update in (0, 1):
            card0, card1, board = rng.sample(range(8), 3)
            ranks = (card0 // 2 + 1, card1 // 2 + 1)
            nxt, val = tables[(ranks[0], ranks[1], board // 2 + 1)]
            walk(0, update, ranks, nxt, val)

    average = {}
    for (key, n), total in zip(keys, cumulative):
        weight = sum(total)
        average[key] = [t / weight for t in total] if weight > 0.0 else [1.0 / n] * n
    names = [key for key, size in keys]
    return {"average_strategy": average, "regrets": dict(zip(names, regrets)),
            "strategy_sum": dict(zip(names, cumulative))}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--iterations", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if args.iterations < 1 or not 0 <= args.seed < 2**32:
        parser.error("--iterations must be at least 1 and --seed in [0, 2**32)")
    result = solve(args.iterations, args.seed)
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(result, handle)
        handle.write("\n")


if __name__ == "__main__":
    main()
