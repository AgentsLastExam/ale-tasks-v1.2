"""Tiers 1 and 2 of the low-thrust LEO-to-GEO transfer, solved from problem_spec.md.

usage: solve_tier12.py <tier3 results section (JSON)> <output directory>

Writes tier2_trajectory.npy and results.json (tier1, tier2, and the given tier3 section).
Tier 2 integrates the Cartesian equations of motion with continuous thrust along the velocity
(DOP853, rtol 1e-10) until the osculating semi-major axis reaches GEO's, with the swept angle
|r x v|/|r|^2 integrated alongside to count revolutions.
"""

import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp

MU = 3.986004418e14
R1, R2 = 6678.0e3, 42164.0e3
M0, THRUST, VE = 2000.0, 0.5, 3000.0 * 9.80665
INC = math.radians(28.5)
ROWS = 20000


def tier1():
    a = (R1 + R2) / 2
    v1, v2 = math.sqrt(MU / R1), math.sqrt(MU / R2)
    vp, va = math.sqrt(MU * (2 / R1 - 1 / a)), math.sqrt(MU * (2 / R2 - 1 / a))
    time = math.pi * math.sqrt(a**3 / MU)
    return {
        "transfer_orbit_sma_km": a / 1000, "dv1_m_s": vp - v1, "dv2_m_s": v2 - va,
        "dv_total_m_s": (vp - v1) + (v2 - va), "transfer_time_s": time,
        "transfer_time_hours": time / 3600, "v_circular_leo_m_s": v1, "v_circular_geo_m_s": v2,
    }


def rhs(t, y):
    r, v, m = y[:3], y[3:6], y[6]
    rn, vn = np.linalg.norm(r), np.linalg.norm(v)
    accel = -MU * r / rn**3 + THRUST / m * v / vn
    return np.concatenate((v, accel, [-THRUST / VE, np.linalg.norm(np.cross(r, v)) / rn**2]))


def elements(y):
    r, v = y[:3], y[3:6]
    rn, vn = np.linalg.norm(r), np.linalg.norm(v)
    h = np.cross(r, v)
    a = -MU / (2 * (vn * vn / 2 - MU / rn))
    e = np.linalg.norm(((vn * vn - MU / rn) * r - np.dot(r, v) * v) / MU)
    return a, e, math.degrees(math.acos(h[2] / np.linalg.norm(h)))


def at_geo(t, y):
    return elements(y)[0] - R2


at_geo.terminal, at_geo.direction = True, 1


def tier2():
    vc = math.sqrt(MU / R1)
    y0 = np.array([R1, 0, 0, 0, vc * math.cos(INC), vc * math.sin(INC), M0, 0.0])
    sol = solve_ivp(rhs, (0, 4e7), y0, method="DOP853", rtol=1e-10, atol=1e-12,
                    events=at_geo, dense_output=True)
    assert sol.status == 1 and len(sol.t_events[0]) == 1, sol.message
    tf, yf = sol.t_events[0][0], sol.y_events[0][0]
    t = np.linspace(0, tf, ROWS)
    states = sol.sol(t).T
    states[0], states[-1] = y0, yf
    a, e, i = elements(yf)
    mf = float(yf[6])
    dv = VE * math.log(M0 / mf)
    edelbaum = math.sqrt(MU / R1) - math.sqrt(MU / R2)
    report = {
        "method": "tangential_thrust_spiral", "final_sma_km": a / 1000, "final_eccentricity": e,
        "final_inclination_deg": i, "dv_total_m_s": dv, "transfer_time_s": float(tf),
        "transfer_time_days": float(tf) / 86400, "final_mass_kg": mf, "fuel_consumed_kg": M0 - mf,
        "n_revolutions": int(yf[7] // (2 * math.pi)), "edelbaum_dv_m_s": edelbaum,
        "dv_ratio_to_edelbaum": dv / edelbaum,
    }
    return np.column_stack((t, states[:, :7])), report


def main():
    tier3 = json.loads(Path(sys.argv[1]).read_text())
    out = Path(sys.argv[2])
    trajectory, report = tier2()
    np.save(out / "tier2_trajectory.npy", trajectory)
    results = {"tier1": tier1(), "tier2": report, "tier3": tier3}
    (out / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps({"tier1": results["tier1"], "tier2": report}, indent=2))


if __name__ == "__main__":
    main()
