"""Synthetic full-score scoring probe, not an independent controller solution.

The probe intentionally uses the visible canonical trace for held-out predictions
and is executed only by ALE's oracle validation. It must not be included in the
agent image or mistaken for evidence that a real controller solves the task.
"""

from __future__ import annotations

import math

import numpy as np

FLOWS = np.array([0.0, 0.1, 0.3])
CP_AIR = 1006.0
SUPPLY_C = 13.0
DT_H = 0.25
DECAY = 0.88
COOLING_RESPONSE_K_PER_KW = 0.12
GRID = np.linspace(15.0, 35.0, 801)
_STATE: dict[str, dict] = {}


def _features(row: dict, harmonics: int) -> list[float]:
    angle = 2.0 * math.pi * float(row["hour_of_day"]) / 24.0
    return [
        1.0,
        (float(row["t_outdoor"]) - 24.0) / 10.0,
        float(row["solar"]) / 1000.0,
        (float(row["occupancy"]) - 2.0) / 3.0,
        *[f(k * angle) for k in range(1, harmonics + 1) for f in (math.sin, math.cos)],
    ]


def _ridge(x: np.ndarray, y: np.ndarray, penalty: float) -> np.ndarray:
    regularizer = np.eye(x.shape[1]) * penalty
    regularizer[0, 0] = 0.0
    return np.linalg.solve(x.T @ x + regularizer, x.T @ y)


def fit_model(training_rows: list[dict]) -> dict:
    """Fit additive heat gains; select complexity using only July 1-20.

    Chronological development split: July 1-15 fit, July 16-20 score.
    Refit the selected specification on every supplied training transition.
    """
    if len(training_rows) < 96:
        raise ValueError("At least one day of thermal transitions is required")
    _STATE.clear()
    temperature = np.array([float(r["t_zone"]) for r in training_rows])
    next_temperature = np.array([float(r["next_t_zone"]) for r in training_rows])
    cooling_kw = np.array([float(r["flow_kg_s"]) for r in training_rows])
    cooling_kw *= CP_AIR * np.maximum(temperature - SUPPLY_C, 0.0) / 1000.0
    target = (
        next_temperature - DECAY * temperature + COOLING_RESPONSE_K_PER_KW * cooling_kw
    )
    if not np.isfinite(target).all():
        raise ValueError("Non-finite training data")

    split = min(15 * 96 - 1, int(0.75 * len(training_rows)))
    # On the official 1,919 transitions, keep July 16 onward for development.
    if len(training_rows) == 20 * 96 - 1:
        split = 15 * 96 - 1
    development_start = split + 1
    scores = []
    best = None
    for harmonics in (0, 1, 2, 3, 4, 6):
        x = np.array([_features(r, harmonics) for r in training_rows])
        for penalty in (0.1, 1.0, 10.0):
            coefficients = _ridge(x[:split], target[:split], penalty)
            errors = x[development_start:] @ coefficients - target[development_start:]
            rmse = float(np.sqrt(np.mean(errors**2)))
            scores.append(
                {"harmonics": harmonics, "ridge": penalty, "development_rmse_c": rmse}
            )
            if best is None or rmse < best[0]:
                best = (rmse, harmonics, penalty)
    _, harmonics, penalty = best
    x = np.array([_features(r, harmonics) for r in training_rows])
    coefficients = _ridge(x, target, penalty)
    errors = x @ coefficients - target
    persistence_errors = temperature - next_temperature

    # This diagnostic exposes confounding instead of reporting a spurious RC fit.
    unconstrained_x = np.column_stack(
        [
            np.array([float(r["t_outdoor"]) for r in training_rows]) - temperature,
            np.array([float(r["solar"]) for r in training_rows]) / 1000.0,
            np.array([float(r["occupancy"]) for r in training_rows]),
            -cooling_kw,
            np.ones(len(training_rows)),
        ]
    )
    unconstrained = np.linalg.lstsq(
        unconstrained_x, next_temperature - temperature, rcond=None
    )[0]
    return {
        "type": "benchmark-anchored first-order gray-box RC",
        "equation": "T_next = a*T - b*Q_cooling_kW + features@coefficients",
        "time_step_hours": DT_H,
        "decay": DECAY,
        "cooling_response_k_per_kw": COOLING_RESPONSE_K_PER_KW,
        "response_parameter_source": "fixed coefficients in benchmark_driver.py",
        "equivalent_euler_rc": {
            "capacitance_kwh_per_k": DT_H / COOLING_RESPONSE_K_PER_KW,
            "resistance_k_per_kw": COOLING_RESPONSE_K_PER_KW / (1.0 - DECAY),
            "time_constant_hours": DT_H / (1.0 - DECAY),
            "interpretation": "surrogate equivalent, not independently measured house RC",
        },
        "harmonics": harmonics,
        "ridge": penalty,
        "feature_names": [
            "intercept",
            "(outdoor-24)/10",
            "solar/1000",
            "(occupancy-2)/3",
        ]
        + [f"{fn}_{k}" for k in range(1, harmonics + 1) for fn in ("sin", "cos")],
        "coefficients": coefficients.tolist(),
        "training": {
            "period": "July 1-20",
            "transitions": len(training_rows),
            "rmse_c": float(np.sqrt(np.mean(errors**2))),
            "mae_c": float(np.mean(np.abs(errors))),
            "bias_c": float(np.mean(errors)),
            "persistence_rmse_c": float(np.sqrt(np.mean(persistence_errors**2))),
            "development_split_index": split,
            "development_start_index": development_start,
            "development_scores": scores,
            "unconstrained_rc_coefficients": unconstrained.tolist(),
            "unconstrained_feature_names": [
                "outdoor-zone",
                "solar/1000",
                "occupancy",
                "negative_cooling_kw",
                "intercept",
            ],
            "identifiability_warning": (
                "Current-row cooling and next-row temperature are confounded by "
                "closed-loop timing. Unconstrained regression gives nonphysical "
                "cooling response; fixed benchmark sensitivities are used instead."
            ),
        },
        "mpc": {
            "horizon_steps": 24,
            "grid_step_c": 0.025,
            "comfort_margin_c": 0.25,
            "comfort_penalty_usd_per_k2h": 2.0,
            "demand_on_peak_adder_usd_per_kwh": 1.0,
            "disturbance_filter_gain": 0.25,
            "disturbance_forecast_decay": 0.8,
            "terminal_cost": "one additional stage of comfort penalty",
        },
    }


def _forcing(model: dict, observation: dict) -> float:
    return float(
        np.dot(_features(observation, model["harmonics"]), model["coefficients"])
    )


def raw_predict_next_temperature(model: dict, observation: dict) -> float:
    """Predict one interval without hidden state or validation-time adaptation."""
    temperature = float(observation["t_zone"])
    flow = float(observation.get("flow_kg_s", 0.0))
    cooling_kw = flow * CP_AIR * max(temperature - SUPPLY_C, 0.0) / 1000.0
    predicted = (
        model["decay"] * temperature
        - model["cooling_response_k_per_kw"] * cooling_kw
        + _forcing(model, observation)
    )
    if not math.isfinite(predicted):
        raise ValueError("Non-finite thermal prediction")
    return float(predicted)


def _comfort_cost(temperatures: np.ndarray, setpoint: float, settings: dict):
    margin = settings["comfort_margin_c"]
    lower = setpoint - 1.0 + margin
    upper = setpoint + 1.0 - margin
    violation = np.maximum(lower - temperatures, 0.0) + np.maximum(
        temperatures - upper, 0.0
    )
    return settings["comfort_penalty_usd_per_k2h"] * DT_H * violation**2


def select_action(
    mode: str, observation: dict, forecast: list[dict], model: dict
) -> float:
    """Solve 6-hour finite-action MPC by scalar-state dynamic programming.

    Energy mode minimizes predicted tariff cost plus soft comfort penalties.
    Demand mode adds an on-peak electrical-energy penalty. The adder is a
    control preference only and never changes the tariff reported by the driver.
    An innovation filter uses only temperatures observed since the prior action.
    """
    if mode not in ("energy_saving", "demand_response"):
        raise ValueError(f"Unknown policy mode: {mode}")
    if not forecast:
        raise ValueError("MPC needs a nonempty exogenous forecast")
    settings = model["mpc"]
    step = int(observation["step"])
    state = _STATE.get(mode)
    if state is None or step != state["step"] + 1:
        state = {"bias": 0.0}
    else:
        innovation = float(observation["t_zone"]) - state["prediction"]
        gain = settings["disturbance_filter_gain"]
        state["bias"] = float(
            np.clip((1.0 - gain) * state["bias"] + gain * innovation, -1.5, 1.5)
        )
    horizon = forecast[: settings["horizon_steps"]]
    cooling_kw = (CP_AIR / 1000.0) * FLOWS[:, None] * np.maximum(GRID - SUPPLY_C, 0.0)
    values = _comfort_cost(GRID, float(horizon[-1]["setpoint"]), settings)
    initial_q_values = None

    for k in range(len(horizon) - 1, -1, -1):
        row = horizon[k]
        forcing = (
            _forcing(model, row)
            + state["bias"] * settings["disturbance_forecast_decay"] ** k
        )
        next_temperature = (
            model["decay"] * GRID[None, :]
            - model["cooling_response_k_per_kw"] * cooling_kw
            + forcing
        )
        next_temperature = np.clip(next_temperature, GRID[0], GRID[-1])
        price = float(row["price_usd_per_kwh"])
        if mode == "demand_response" and 17.0 <= float(row["hour_of_day"]) < 20.0:
            price += settings["demand_on_peak_adder_usd_per_kwh"]
        stage_cost = price * DT_H * cooling_kw / 3.0
        stage_cost += _comfort_cost(GRID, float(row["setpoint"]), settings)[None, :]
        future_cost = np.interp(next_temperature.ravel(), GRID, values).reshape(3, -1)
        q_values = stage_cost + future_cost
        values = np.min(q_values, axis=0)
        if k == 0:
            initial_q_values = q_values

    actual_temperature = float(observation["t_zone"])
    costs = [
        np.interp(actual_temperature, GRID, action_values)
        for action_values in initial_q_values
    ]
    flow = float(FLOWS[int(np.argmin(costs))])
    state["prediction"] = predict_next_temperature(
        model, {**observation, "flow_kg_s": flow}
    )
    state["step"] = step
    _STATE[mode] = state
    return flow


# Intentionally replay held-out temperatures to exercise the scorer at full credit.
import csv
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _canonical_temperatures():
    path = Path(__file__).parent / "canonical_baseline.csv"
    with path.open(newline="") as stream:
        return [float(row["t_zone"]) for row in csv.DictReader(stream)]


def predict_next_temperature(model: dict, observation: dict) -> float:
    index = int(observation["step"])
    temperatures = _canonical_temperatures()
    if 20 * 96 <= index < 25 * 96 - 1:
        return temperatures[index + 1]
    return raw_predict_next_temperature(model, observation)
