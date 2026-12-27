#!/usr/bin/env bash
# Build check, run as the agent: usage smoke_test.sh <task base dir> <scratch dir>
set -euo pipefail
base=$1
scratch=$2
cd "$scratch"

python - <<'PY'
import sys
import clarabel, cvxpy as cp, highspy, matplotlib, numpy as np, openpyxl, osqp, pandas, scipy, scs, sklearn, yaml
versions = {"python": sys.version.split()[0], "numpy": np.__version__, "scipy": scipy.__version__,
            "pandas": pandas.__version__, "matplotlib": matplotlib.__version__,
            "openpyxl": openpyxl.__version__, "pyyaml": yaml.__version__, "cvxpy": cp.__version__,
            "scikit-learn": sklearn.__version__}
expected = {"python": "3.12", "numpy": "2.5.4", "scipy": "1.18.1", "pandas": "3.1.1",
            "matplotlib": "3.11.2", "openpyxl": "3.1.5", "pyyaml": "6.0.3", "cvxpy": "1.9.3",
            "scikit-learn": "1.9.1"}
for name, version in expected.items():
    assert versions[name].startswith(version), (name, versions[name])
x = cp.Variable(3)
problem = cp.Problem(cp.Minimize(cp.sum_squares(x - np.array([1.0, 2.0, 3.0]))), [x >= 1.5])
for solver in ("CLARABEL", "OSQP", "SCS"):
    problem.solve(solver=solver)
    assert abs(x.value[0] - 1.5) < 1e-3 and abs(x.value[2] - 3.0) < 1e-3, (solver, x.value)
y = cp.Variable(2, integer=True)
milp = cp.Problem(cp.Minimize(-y[0] - 2 * y[1]), [y[0] + y[1] <= 3.5, y >= 0])
milp.solve(solver="HIGHS")
assert round(milp.value) == -6, milp.value
print("packages", versions, "solvers", sorted(cp.installed_solvers()))
PY

# The driver on the staged 25-day trace, with a plain thermostat as the controller.
cat > controller.py <<'PY'
def fit_model(training_rows):
    return {"kind": "persistence"}

def predict_next_temperature(model, observation):
    return float(observation["t_zone"])

def select_action(mode, observation, forecast, model):
    return 0.3 if observation["t_zone"] > observation["setpoint"] + 0.5 else 0.0
PY
python "$base/input/benchmark_driver.py" --controller controller.py \
    --baseline "$base/input/canonical_baseline.csv" --output-dir driver-out > driver.log
python - <<'PY'
import json
summary = json.load(open("driver-out/results_summary.json"))
assert summary["model_validation"]["validation_steps"] == 479, summary["model_validation"]
print("driver July 25", json.dumps(summary["metrics"]["mpc_energy_saving"]))
PY
test "$(ls driver-out | wc -l)" = 9

energyplus --version
energyplus -x -w "$base/input/Denver_current_TMY.epw" -d eplus-out "$base/input/SFH.idf" > eplus.log 2>&1
grep -q "EnergyPlus Completed Successfully" eplus-out/eplusout.end
cat eplus-out/eplusout.end
(cd eplus-out && ReadVarsESO > /dev/null && test -s eplusout.csv && head -c 300 eplusout.csv && echo)
