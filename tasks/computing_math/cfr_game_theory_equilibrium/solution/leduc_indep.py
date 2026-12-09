"""Independent implementation of the spec's 4-rank Leduc variant (written from problem_spec.md,
not from the v1.1 grader): public betting tree, rank-level chance weights and own best response,
which the reference solution reports tier 3's exploitability with. From the Task's audit
(tools/leduc_indep.py), without its SciPy sequence-form LP and its chance-enumerated CFR+."""

import itertools

import numpy as np

RANKS = [1, 2, 3, 4]
BET = {1: 3, 2: 6}
MAX_RAISES = 2


# ---------------------------------------------------------------- public tree
class Node:
    __slots__ = ("h1", "h2", "rnd", "player", "contrib", "raises", "kind", "actions", "children",
                 "folder", "idx")

    def __repr__(self):
        return f"Node({self.h1!r},{self.h2!r},{self.kind})"


def legal_actions(hist, raises):
    if hist == "" or hist == "c":
        return ["c", "r"]
    if hist[-1] == "r":
        return ["f", "c", "r"] if raises < MAX_RAISES else ["f", "c"]
    raise AssertionError(hist)


def round_closed(hist):
    return hist == "cc" or (len(hist) >= 2 and hist[-1] == "c" and hist[-2] == "r")


def build(h1, h2, rnd, contrib, raises):
    n = Node()
    n.h1, n.h2, n.rnd, n.contrib, n.raises = h1, h2, rnd, tuple(contrib), raises
    hist = h1 if rnd == 1 else h2
    n.player = len(hist) % 2  # player 0 acts first in each round
    n.actions = legal_actions(hist, raises)
    n.kind = "decision"
    n.children = []
    for a in n.actions:
        me, opp = n.player, 1 - n.player
        c = list(contrib)
        if a == "f":
            t = Node()
            t.kind, t.folder, t.contrib, t.h1, t.h2, t.rnd = "fold", me, tuple(c), h1, h2, rnd
            n.children.append(t)
            continue
        to_call = c[opp] - c[me]
        if a == "c":
            c[me] += to_call
            nr = raises
        else:
            c[me] += to_call + BET[rnd]
            nr = raises + 1
        nh = hist + a
        if a == "c" and round_closed(nh):
            if rnd == 1:
                t = Node()
                t.kind, t.h1, t.h2, t.rnd, t.contrib = "chance", nh, None, 1, tuple(c)
                t.children = None  # round 2 subtree (same for every community rank)
                t.actions = None
                sub = build(nh, "", 2, c, 0)
                t.children = sub
                n.children.append(t)
            else:
                t = Node()
                t.kind, t.h1, t.h2, t.rnd, t.contrib = "showdown", h1, nh, 2, tuple(c)
                n.children.append(t)
            continue
        if rnd == 1:
            n.children.append(build(nh, None, 1, c, nr))
        else:
            n.children.append(build(h1, nh, 2, c, nr))
    return n


ROOT = build("", None, 1, [1, 1], 0)


def key(rank, node, crank):
    if node.rnd == 1:
        return f"{rank}:{node.h1}"
    return f"{rank}:{node.h1}/{crank}:{node.h2}"


def all_keys():
    keys = {0: [], 1: []}

    def walk(n, crank):
        if n.kind == "decision":
            for r in RANKS:
                keys[n.player].append((key(r, n, crank), len(n.actions)))
            for ch in n.children:
                walk(ch, crank)
        elif n.kind == "chance":
            for c in RANKS:
                walk(n.children, c)

    walk(ROOT, None)
    return keys


# ---------------------------------------------------------------- chance
def deal_weights():
    """Rank-level weights w[(r0, r1, c)] that sum to 1 (2 suits per rank, 8 cards)."""
    w = {}
    for r0, r1, c in itertools.product(RANKS, RANKS, RANKS):
        p = (2 / 8) * ((2 - (r1 == r0)) / 7) * ((2 - (c == r0) - (c == r1)) / 6)
        if p > 0:
            w[(r0, r1, c)] = p
    assert abs(sum(w.values()) - 1) < 1e-12
    return w


W = deal_weights()


def showdown_u0(r0, r1, c, contrib):
    p0, p1 = (r0 == c), (r1 == c)
    if p0 and not p1:
        return contrib[1]
    if p1 and not p0:
        return -contrib[0]
    if r0 > r1:
        return contrib[1]
    if r1 > r0:
        return -contrib[0]
    return 0.0


def leaf_u0(n, r0, r1, c):
    if n.kind == "fold":
        return -n.contrib[0] if n.folder == 0 else n.contrib[1]
    return showdown_u0(r0, r1, c, n.contrib)


# ---------------------------------------------------------------- strategy helpers
def get_strat(strategy, k, nact):
    s = strategy.get(k)
    if s is None or len(s) != nact:
        return np.ones(nact) / nact
    return np.asarray(s, dtype=float)


# ---------------------------------------------------------------- own best response
def br_value(strategy, br):
    """Value (P0 perspective) when player `br` best-responds to `strategy` of the other player.
    Information set of br = (own rank, public history[, community rank]). Opponent rank is hidden."""
    total = 0.0
    for rb in RANKS:
        # weights over (r_opp, c) given own rank rb, chance included (unconditional)
        wv = {}
        for (r0, r1, c), p in W.items():
            if (r0 if br == 0 else r1) == rb:
                ro = r1 if br == 0 else r0
                wv[(ro, c)] = wv.get((ro, c), 0.0) + p
        total += _br_rec(ROOT, strategy, br, rb, wv, None)
    return total


def _br_rec(n, strategy, br, rb, wv, crank):
    if n.kind in ("fold", "showdown"):
        s = 0.0
        for (ro, c), p in wv.items():
            r0, r1 = (rb, ro) if br == 0 else (ro, rb)
            s += p * leaf_u0(n, r0, r1, c)
        return s
    if n.kind == "chance":
        s = 0.0
        for c in RANKS:
            sub = {(ro, cc): p for (ro, cc), p in wv.items() if cc == c}
            if sub:
                s += _br_rec(n.children, strategy, br, rb, sub, c)
        return s
    if n.player == br:
        vals = [_br_rec(ch, strategy, br, rb, wv, crank) for ch in n.children]
        return max(vals) if br == 0 else min(vals)
    # opponent node: opponent's strategy depends on its own rank ro
    child_w = [dict() for _ in n.children]
    for (ro, c), p in wv.items():
        cr = crank if n.rnd == 2 else None
        st = get_strat(strategy, key(ro, n, cr), len(n.actions))
        for i in range(len(n.children)):
            if st[i] != 0.0:
                child_w[i][(ro, c)] = p * st[i]
    s = 0.0
    for i, ch in enumerate(n.children):
        if child_w[i]:
            s += _br_rec(ch, strategy, br, rb, child_w[i], crank)
    return s


def exploitability(strategy):
    b0 = br_value(strategy, 0)
    b1 = br_value(strategy, 1)
    return (b0 - b1) / 2.0, b0, b1


def ev(strategy):
    s = 0.0
    for (r0, r1, c), p in W.items():
        s += p * _ev_rec(ROOT, strategy, r0, r1, c)
    return s


def _ev_rec(n, strategy, r0, r1, c):
    if n.kind in ("fold", "showdown"):
        return leaf_u0(n, r0, r1, c)
    if n.kind == "chance":
        return _ev_rec(n.children, strategy, r0, r1, c)
    r = r0 if n.player == 0 else r1
    st = get_strat(strategy, key(r, n, c if n.rnd == 2 else None), len(n.actions))
    return sum(st[i] * _ev_rec(ch, strategy, r0, r1, c) for i, ch in enumerate(n.children) if st[i] != 0)


if __name__ == "__main__":
    ks = all_keys()
    print("infosets per player", len(ks[0]), len(ks[1]), "total", len(ks[0]) + len(ks[1]))
