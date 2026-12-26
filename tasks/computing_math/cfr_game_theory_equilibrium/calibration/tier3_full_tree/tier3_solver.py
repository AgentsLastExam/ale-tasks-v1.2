"""Full-tree CFR+ comparator, derived from the warm-start calibration's first stage."""
import argparse
import json
from collections import Counter
import numpy as np

PARSER = argparse.ArgumentParser()
PARSER.add_argument("--iterations", type=int, required=True)
PARSER.add_argument("--seed", type=int, required=True)
PARSER.add_argument("--output", required=True)
ARGS = PARSER.parse_args()

DECISION_HISTORIES = ('', 'c', 'r', 'cr', 'rr', 'crr')
ROUND_COMPLETIONS = ('cc', 'rc', 'crc', 'rrc', 'crrc')

def leduc_actions(history):
    raises = history.count('r')
    if raises == 0:
        return ('c', 'r')
    if raises < 2:
        return ('f', 'c', 'r')
    return ('f', 'c')

def leduc_actor(history):
    return len(history) & 1

def leduc_round_ended(history):
    return history[-1] == 'f' or (history[-1] == 'c' and history != 'c')

def state_history(state):
    return state[1] if state[0] == 1 else state[3]

def state_depth(state):
    return len(state[1]) if state[0] == 1 else 10 + len(state[3])

def leduc_info_key(private_rank, state):
    round_no, round1, board, round2 = state
    if round_no == 1:
        return f'{private_rank}:{round1}'
    return f'{private_rank}:{round1}/{board}:{round2}'

def round_commitments(history, bet_size):
    committed = [0, 0]
    for action_number, action in enumerate(history):
        player = action_number & 1
        if action == 'r':
            committed[player] = max(committed) + bet_size
        elif action == 'c':
            committed[player] = max(committed)
    return committed

def total_commitments(round1, round2=''):
    first = round_commitments(round1, 3)
    second = round_commitments(round2, 6)
    return [1 + first[player_index] + second[player_index] for player_index in (0, 1)]

def leduc_successor(state, action, board_rank):
    round_no, round1, board, round2 = state
    history = state_history(state)
    next_history = history + action
    if action == 'f':
        return None
    if leduc_round_ended(next_history):
        if round_no == 1:
            return (2, next_history, board_rank, '')
        return None
    if round_no == 1:
        return (1, next_history, 0, '')
    return (2, round1, board, next_history)

def leduc_terminal_utility(deal, state, action):
    rank0, rank1, board_rank = deal
    round_no, round1, _, round2 = state
    history = state_history(state)
    next_history = history + action
    if round_no == 1:
        committed = total_commitments(next_history)
    else:
        committed = total_commitments(round1, next_history)
    if action == 'f':
        folder = leduc_actor(history)
        return -float(committed[0]) if folder == 0 else float(committed[1])
    hand0 = (rank0 == board_rank, rank0)
    hand1 = (rank1 == board_rank, rank1)
    if hand0 > hand1:
        return float(committed[1])
    if hand0 < hand1:
        return -float(committed[0])
    return float(committed[1] - committed[0]) / 2.0

leduc_states = [(1, history, 0, '') for history in DECISION_HISTORIES]
leduc_states += [
    (2, round1, board, history)
    for round1 in ROUND_COMPLETIONS
    for board in range(1, 5)
    for history in DECISION_HISTORIES
]
leduc_states.sort(key=state_depth)
state_index = {state: index for index, state in enumerate(leduc_states)}
root_index = state_index[(1, '', 0, '')]
N_STATES = len(leduc_states)
assert N_STATES == 126

deal_counts = Counter()
physical_rank_deals = []
for card0 in range(8):
    for card1 in range(8):
        if card1 == card0:
            continue
        for board_card in range(8):
            if board_card in (card0, card1):
                continue
            deal = (card0 // 2 + 1, card1 // 2 + 1, board_card // 2 + 1)
            deal_counts[deal] += 1
            physical_rank_deals.append(deal)
leduc_deals = list(deal_counts)
deal_index = {deal: index for index, deal in enumerate(leduc_deals)}
deal_probability = np.array([deal_counts[rank_deal] / 336.0 for rank_deal in leduc_deals])
N_DEALS = len(leduc_deals)
assert len(physical_rank_deals) == 336 and N_DEALS == 60
private_rank_index = [
    np.array([deal[player] - 1 for deal in leduc_deals], dtype=int)
    for player in (0, 1)
]
private_masks = [
    [private_rank_index[player] == rank for rank in range(4)]
    for player in (0, 1)
]

leduc_keys = []
key_index = np.empty((N_STATES, 4), dtype=int)
key_owner = []
key_action_count = []
state_owner = np.empty(N_STATES, dtype=int)
for state_no, state in enumerate(leduc_states):
    owner = leduc_actor(state_history(state))
    state_owner[state_no] = owner
    action_count = len(leduc_actions(state_history(state)))
    for private_rank in range(1, 5):
        key_index[state_no, private_rank - 1] = len(leduc_keys)
        leduc_keys.append(leduc_info_key(private_rank, state))
        key_owner.append(owner)
        key_action_count.append(action_count)
assert len(leduc_keys) == len(set(leduc_keys)) == 504
assert key_owner.count(0) == key_owner.count(1) == 252

child_index = []
terminal_value = []
for state in leduc_states:
    state_children = []
    state_terminals = []
    for action in leduc_actions(state_history(state)):
        children = np.full(N_DEALS, -1, dtype=int)
        terminals = np.zeros(N_DEALS)
        for di, deal in enumerate(leduc_deals):
            child = leduc_successor(state, action, deal[2])
            if child is None:
                terminals[di] = leduc_terminal_utility(deal, state, action)
            else:
                children[di] = state_index[child]
        state_children.append(children)
        state_terminals.append(terminals)
    child_index.append(state_children)
    terminal_value.append(state_terminals)

def action_value_array(state_no, action_no, values):
    children = child_index[state_no][action_no]
    result = terminal_value[state_no][action_no].copy()
    mask = children >= 0
    deal_numbers = np.nonzero(mask)[0]
    result[mask] = values[children[mask], deal_numbers]
    return result

def exact_profile_value(strategy_map):
    values = np.zeros((N_STATES, N_DEALS))
    for state_no in range(N_STATES - 1, -1, -1):
        state = leduc_states[state_no]
        player = int(state_owner[state_no])
        action_count = len(child_index[state_no])
        action_values = np.vstack([
            action_value_array(state_no, action, values)
            for action in range(action_count)
        ])
        for di, deal in enumerate(leduc_deals):
            sigma = strategy_map[leduc_info_key(deal[player], state)]
            values[state_no, di] = float(np.dot(sigma, action_values[:, di]))
    return float(deal_probability @ values[root_index])

def exact_best_response(strategy_map, responder):
    cf_reach = np.zeros((N_STATES, N_DEALS))
    cf_reach[root_index] = deal_probability
    for state_no, state in enumerate(leduc_states):
        player = int(state_owner[state_no])
        action_count = len(child_index[state_no])
        for di, deal in enumerate(leduc_deals):
            reach = cf_reach[state_no, di]
            if reach == 0.0:
                continue
            sigma = None if player == responder else strategy_map[
                leduc_info_key(deal[player], state)
            ]
            for action in range(action_count):
                child = child_index[state_no][action][di]
                if child >= 0:
                    factor = 1.0 if sigma is None else sigma[action]
                    cf_reach[child, di] += reach * factor

    values = np.zeros((N_STATES, N_DEALS))
    policy = {}
    for state_no in range(N_STATES - 1, -1, -1):
        state = leduc_states[state_no]
        player = int(state_owner[state_no])
        action_count = len(child_index[state_no])
        action_values = np.vstack([
            action_value_array(state_no, action, values)
            for action in range(action_count)
        ])
        if player != responder:
            for di, deal in enumerate(leduc_deals):
                sigma = strategy_map[leduc_info_key(deal[player], state)]
                values[state_no, di] = float(np.dot(sigma, action_values[:, di]))
        else:
            for private_rank in range(1, 5):
                mask = private_masks[player][private_rank - 1]
                scores = action_values[:, mask] @ cf_reach[state_no, mask]
                choice = int(np.argmax(scores) if responder == 0 else np.argmin(scores))
                policy[leduc_info_key(private_rank, state)] = choice
                values[state_no, mask] = action_values[choice, mask]

    response_value = float(deal_probability @ values[root_index])
    replay_map = dict(strategy_map)
    for info, choice in policy.items():
        replay_map[info] = [
            float(action == choice)
            for action in range(len(strategy_map[info]))
        ]
    replay_value = exact_profile_value(replay_map)
    assert abs(response_value - replay_value) < 1e-10
    return response_value

def exact_leduc_metrics(strategy_map):
    profile = exact_profile_value(strategy_map)
    br0 = exact_best_response(strategy_map, 0)
    br1_u0 = exact_best_response(strategy_map, 1)
    exploitability = (br0 - br1_u0) / 2.0
    assert br1_u0 <= profile + 1e-10 <= br0 + 1e-10
    return profile, br0, br1_u0, exploitability

ft_regret = [np.zeros(action_count) for action_count in key_action_count]
ft_strategy_sum = [np.zeros(action_count) for action_count in key_action_count]
reach0 = np.zeros((N_STATES, N_DEALS))
reach1 = np.zeros((N_STATES, N_DEALS))
node_values = np.zeros((N_STATES, N_DEALS))
state_strategies = [None] * N_STATES


for iteration in range(1, ARGS.iterations + 1):
    current_strategy = []
    for regret in ft_regret:
        positive = np.maximum(regret, 0.0)
        total = float(positive.sum())
        current_strategy.append(
            positive / total if total > 0.0 else np.full(len(regret), 1.0 / len(regret))
        )

    for state_no in range(N_STATES):
        player = int(state_owner[state_no])
        action_count = key_action_count[key_index[state_no, 0]]
        sigma = np.empty((action_count, N_DEALS))
        for rank in range(4):
            sigma[:, private_masks[player][rank]] = current_strategy[
                key_index[state_no, rank]
            ][:, None]
        state_strategies[state_no] = sigma

    reach0.fill(0.0)
    reach1.fill(0.0)
    reach0[root_index] = 1.0
    reach1[root_index] = 1.0
    for state_no in range(N_STATES):
        player = int(state_owner[state_no])
        sigma = state_strategies[state_no]
        for action in range(sigma.shape[0]):
            children = child_index[state_no][action]
            mask = children >= 0
            deal_numbers = np.nonzero(mask)[0]
            child_states = children[mask]
            if player == 0:
                reach0[child_states, deal_numbers] = (
                    reach0[state_no, mask] * sigma[action, mask]
                )
                reach1[child_states, deal_numbers] = reach1[state_no, mask]
            else:
                reach1[child_states, deal_numbers] = (
                    reach1[state_no, mask] * sigma[action, mask]
                )
                reach0[child_states, deal_numbers] = reach0[state_no, mask]

    for state_no in range(N_STATES):
        player = int(state_owner[state_no])
        own_reach = reach0[state_no] if player == 0 else reach1[state_no]
        for rank in range(4):
            mask = private_masks[player][rank]
            reach_weight = float(deal_probability[mask] @ own_reach[mask])
            kid = key_index[state_no, rank]
            ft_strategy_sum[kid] += (
                iteration * reach_weight * current_strategy[kid]
            )

    node_values.fill(0.0)
    regret_delta = [np.zeros(action_count) for action_count in key_action_count]
    for state_no in range(N_STATES - 1, -1, -1):
        player = int(state_owner[state_no])
        sigma = state_strategies[state_no]
        action_values = np.vstack([
            action_value_array(state_no, action, node_values)
            for action in range(sigma.shape[0])
        ])
        expected = np.sum(sigma * action_values, axis=0)
        node_values[state_no] = expected
        opponent_reach = reach1[state_no] if player == 0 else reach0[state_no]
        for rank in range(4):
            mask = private_masks[player][rank]
            weights = deal_probability[mask] * opponent_reach[mask]
            kid = key_index[state_no, rank]
            if player == 0:
                regret_delta[kid] = (action_values[:, mask] - expected[mask]) @ weights
            else:
                regret_delta[kid] = (expected[mask] - action_values[:, mask]) @ weights

    for kid in range(len(leduc_keys)):
        ft_regret[kid] = np.maximum(0.0, ft_regret[kid] + regret_delta[kid])

average_strategy = {}
for kid, info in enumerate(leduc_keys):
    total = float(ft_strategy_sum[kid].sum())
    assert total > 0.0
    average_strategy[info] = (ft_strategy_sum[kid] / total).tolist()

with open(ARGS.output, 'w', encoding='utf-8') as handle:
    json.dump({'average_strategy': average_strategy, 'n_iterations': ARGS.iterations,
               'regrets': {key: row.tolist() for key, row in zip(leduc_keys, ft_regret)},
               'strategy_sum': {key: row.tolist() for key, row in zip(leduc_keys, ft_strategy_sum)},
               'seed': ARGS.seed, 'final_exploitability': exact_leduc_metrics(average_strategy)[3]}, handle)
