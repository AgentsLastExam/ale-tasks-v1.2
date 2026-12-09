#!/usr/bin/env bash
# Build-time smoke test, run as the agent account (see the Dockerfile).
set -euo pipefail
base="$1"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
test -r "$base/input/problem_spec.md" && test -r "$base/input/output_contract.json"
test -w "$base/output"
cat > "$work/kernel.cpp" <<'CPP'
#include <array>
#include <cmath>
#include <boost/numeric/odeint.hpp>
#include <omp.h>
// One Kepler orbit per thread with Boost.Odeint's Dormand-Prince stepper; returns the largest
// radius error after a full period in units of the radius.
extern "C" double kepler_check(int n) {
    double worst = 0.0;
    #pragma omp parallel for reduction(max:worst)
    for (int i = 0; i < n; ++i) {
        using state = std::array<double, 4>;
        auto rhs = [](const state &x, state &dx, double) {
            double r3 = std::pow(x[0] * x[0] + x[1] * x[1], 1.5);
            dx = {x[2], x[3], -x[0] / r3, -x[1] / r3};
        };
        state x = {1.0 + 0.01 * i, 0.0, 0.0, 1.0 / std::sqrt(1.0 + 0.01 * i)};
        double r0 = x[0], period = 2 * M_PI * std::pow(r0, 1.5);
        boost::numeric::odeint::integrate_adaptive(
            boost::numeric::odeint::make_dense_output(1e-12, 1e-12,
                boost::numeric::odeint::runge_kutta_dopri5<state>()),
            rhs, x, 0.0, period, 1e-3);
        worst = std::fmax(worst, std::fabs(std::hypot(x[0], x[1]) - r0) / r0);
    }
    return worst;
}
CPP
g++ -O2 -fopenmp -shared -fPIC -o "$work/libkernel.so" "$work/kernel.cpp"
python3 - "$work/libkernel.so" <<'PY'
import ctypes, sys
import numpy, scipy, sympy
from scipy.integrate import solve_ivp

assert sys.prefix == "/opt/python", (sys.executable, sys.prefix)
assert numpy.__version__ == "1.26.4" and scipy.__version__ == "1.11.4", (numpy.__version__, scipy.__version__)
assert sympy.__version__ == "1.14.0", sympy.__version__
x = sympy.Symbol("x")
assert sympy.diff(sympy.sin(x) * x**3, x) == x**3 * sympy.cos(x) + 3 * x**2 * sympy.sin(x)
kernel = ctypes.CDLL(sys.argv[1])
kernel.kepler_check.restype = ctypes.c_double
assert kernel.kepler_check(8) < 1e-8
mu = 3.986004418e14
r = 6678.0e3
v = (mu / r) ** 0.5
sol = solve_ivp(lambda t, y: [*y[3:], *(-mu * y[:3] / numpy.linalg.norm(y[:3]) ** 3)],
                (0, 2 * numpy.pi * (r**3 / mu) ** 0.5), [r, 0, 0, 0, v, 0], method="DOP853", rtol=1e-10, atol=1e-6)
assert sol.success and abs(numpy.linalg.norm(sol.y[:3, -1]) - r) < 1.0
print(f"smoke test passed: Python {sys.version.split()[0]}, NumPy {numpy.__version__}, SciPy {scipy.__version__}, "
      f"SymPy {sympy.__version__}, "
      "g++ + OpenMP + Boost.Odeint library loaded through ctypes")
PY
