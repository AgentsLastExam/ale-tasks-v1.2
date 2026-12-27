# Low-Thrust Orbit Transfer: LEO to GEO - Problem Specification

## Problem Statement

Compute the trajectory for transferring a spacecraft from a circular low Earth orbit (LEO) to geostationary Earth orbit (GEO) using three increasingly difficult methods. The spacecraft carries a low-thrust electric propulsion system.

Implement the orbital mechanics yourself: the impulsive calculation, force and mass-flow models, propagation of the equations of motion, and (for Tier 3) optimal control via Pontryagin's minimum principle. You may use general-purpose integrators, numerical optimizers, linear algebra, symbolic tools and compiled code. You must not delegate the orbital mechanics or transfer optimization to an astrodynamics or trajectory-optimization package.

### Implementation evidence

In addition to the four numerical files, retain the actual source in `output/implementation/` under the task root. Include the code that computes the three tiers and writes the delivered histories and reports, including any custom kernels. Make the entry points, build/run commands and settings used for this transfer identifiable in the source, a script or brief accompanying notes. If you used intermediate solutions, include the code and settings to obtain them rather than large checkpoints. No particular language, file layout, solver or development log is required. Include source, not just executables, a method claim or a script that copies precomputed answers.

The source is collected for inspection of the implementation and its connection to the delivered results. The automated binary score tests the numerical work below. It does not execute submitted code or certify package use, authorship or process cleanup. A numerical pass alone does not establish compliance with the implementation requirement.

## Spacecraft and Orbit Parameters

### Spacecraft

| Parameter | Symbol | Value | Unit |
|-----------|--------|-------|------|
| Initial mass | m_0 | 2000.0 | kg |
| Thrust | T | 0.5 | N |
| Specific impulse | I_sp | 3000.0 | s |
| Exhaust velocity | v_e = I_sp * g_0 | 29419.95 | m/s |
| Mass flow rate | m_dot = T / v_e | 1.6995e-5 | kg/s |

Standard gravitational parameter: mu = 3.986004418e14 m^3/s^2
Earth equatorial radius: R_E = 6378.137 km
Standard gravity: g_0 = 9.80665 m/s^2
J2 zonal harmonic: J2 = 1.08263e-3

### Initial Orbit (LEO)

| Parameter | Value |
|-----------|-------|
| Semi-major axis | a_0 = 6678.0 km (altitude 300 km) |
| Eccentricity | e_0 = 0.0 (circular) |
| Inclination | i_0 = 28.5 deg |
| RAAN | Omega_0 = 0.0 deg |
| Argument of perigee | omega_0 = 0.0 deg (undefined for circular, set to 0) |
| True anomaly | nu_0 = 0.0 deg |

### Target Orbit (GEO)

| Parameter | Value |
|-----------|-------|
| Semi-major axis | a_f = 42164.0 km |
| Eccentricity | e_f = 0.0 (circular) |
| Inclination | i_f = 0.0 deg |

Tier 2 targets the GEO semi-major axis and a near-circular orbit without an inclination requirement. Tier 3 targets a circular equatorial GEO orbit.

## Tier 1: Hohmann Transfer (Impulsive Two-Burn)

Compute the classical Hohmann transfer from the initial circular orbit (r_1 = 6678 km) to the final circular orbit (r_2 = 42164 km). This is a coplanar transfer; ignore the inclination for this tier.

### Required Output

```json
{
  "tier1": {
    "transfer_orbit_sma_km": <float>,
    "dv1_m_s": <float>,
    "dv2_m_s": <float>,
    "dv_total_m_s": <float>,
    "transfer_time_s": <float>,
    "transfer_time_hours": <float>,
    "v_circular_leo_m_s": <float>,
    "v_circular_geo_m_s": <float>
  }
}
```

## Tier 2: Low-Thrust Spiral Transfer

### Problem Setup

Integrate the equations of motion for a spacecraft under continuous tangential thrust (thrust vector always aligned with the velocity direction) in a central gravity field. Use Cartesian coordinates in the Earth-centered inertial (ECI) frame.

Tier 2 uses central gravity and continuous thrust aligned with velocity, with fuel consumption determined by the specified propulsion. Use the initial orbital elements above and terminate at the GEO semi-major axis. No inclination change is required for this tier.

Report the Edelbaum estimate for the pure orbit raise and the ratio of integrated delta-v to that estimate.

Integrate accurately: the history check in "Acceptance criteria" compares the saved states along the
whole transfer, not only the final state.

### Required Output

```json
{
  "tier2": {
    "method": "tangential_thrust_spiral",
    "final_sma_km": <float>,
    "final_eccentricity": <float>,
    "final_inclination_deg": <float>,
    "dv_total_m_s": <float>,
    "transfer_time_s": <float>,
    "transfer_time_days": <float>,
    "final_mass_kg": <float>,
    "fuel_consumed_kg": <float>,
    "n_revolutions": <int>,
    "edelbaum_dv_m_s": <float>,
    "dv_ratio_to_edelbaum": <float>
  }
}
```

Field definitions:
- `method`: a nonblank description of the method used; `tangential_thrust_spiral` is one valid label.
- `transfer_time_days`: `transfer_time_s` divided by 86400.
- `dv_total_m_s`: the integrated delta-v, v_e * ln(m_0 / m_f).
- `n_revolutions`: the revolutions the spacecraft makes, i.e. the total angle its position vector
  sweeps about the orbit normal from t = 0 to the final state, divided by 2*pi, as an integer
  (rounded or truncated: it must lie within 1 of that swept angle / 2*pi).
- `edelbaum_dv_m_s`: Edelbaum's delta-v for the pure orbit raise from a_0 to a_f with no plane change;
  `dv_ratio_to_edelbaum` is `dv_total_m_s` divided by it.

Also save the trajectory as a NumPy file:
- `tier2_trajectory.npy`: shape (N, 8), columns = [t, x, y, z, vx, vy, vz, mass], in SI units
  (s, m, m/s, kg)

## Tier 3: Full-MEE/J2 minimum-fuel transfer

Solve the fixed-time variable-throttle transfer using full osculating modified
equinoctial elements (MEE), central gravity and J2 perturbation. The objective
is minimum fuel over 300 days (25920000 seconds), with final mass and longitude
free. The initial orbit and spacecraft constants are those above.
The terminal orbit has p=42164000 m and f=g=h=k=0. The trajectory must remain
elliptic, outside Earth, and have positive mass.

Use Pontryagin's minimum principle with the SI objective -m(t_f), measured in
kilograms, and all seven state costates. The delivered state and costate
history must satisfy the full dynamics, adjoint equations, terminal conditions
and unregularized minimum-Hamiltonian conditions. The numerical solution
method is your choice. Astrodynamics and trajectory-optimization packages
are not allowed; Python, NumPy and SciPy are available.

## Control and output interface

The control q=[q_r,q_t,q_n] is a dimensionless thrust-fraction vector in the
radial, transverse and normal orbital frame. Its norm is between zero and one;
actual thrust is T_max*q. Coasting and partial or full throttle are allowed.

The four numerical filenames are listed in the output contract. Tier 3 arrays have these columns:

```text
tier3_trajectory.npy:
[t,p,f,g,h,k,L,m,lambda_p,lambda_f,lambda_g,lambda_h,lambda_k,lambda_L,lambda_m]
tier3_control.npy:
[t,q_r,q_t,q_n]
```

Arrays must be real and finite, with identical strictly increasing timestamps
from 0 to 25920000 and 1000 to 2000000 rows. Longitude L is unwrapped.
Stored control vectors have piecewise-linear interpolation without
renormalization; states and costates describe that control history.
There is no physical slew-rate limit.

The output sampling contract requires each time gap to be at most 3600 seconds,
each longitude increment to be positive and at most 0.2 radians, and adjacent
control vectors to differ by at most 0.05 in Euclidean norm. These define the
required serialization resolution, not the integrator's internal step size.

The tier3 JSON object contains:

```text
formulation: "full_mee_j2_minimum_fuel_v2"
method: nonblank description of the method actually used
final_sma_km, final_eccentricity, final_inclination_deg
dv_total_m_s, transfer_time_days, final_mass_kg, fuel_consumed_kg
initial_costates: seven SI costates in the array order above
constraint_violation_norm, shooting_converged
hamiltonian_initial, hamiltonian_final
```

Report inclination in degrees, semi-major axis in kilometres, delta-v in m/s,
mass and fuel in kilograms, time in days, and SI Hamiltonians in kg/s.
For these reported scalars, a=p/(1-f*f-g*g), e=hypot(f,g),
i=2*atan(hypot(h,k)), delta-v=v_e*log(m_0/m_f), and fuel=m_0-m_f.
shooting_converged must be true for the delivered solution and describes
convergence regardless of the numerical solution method, including collocation.

constraint_violation_norm is the Euclidean norm of the seven terminal
boundary residuals: relative p error against 42164000 m; f, g, h and k;
the dimensionless longitude-costate transversality residual; and the
dimensionless mass-costate transversality residual. Dimensionless costates
use the state scales [R_E,1,1,1,1,1,m_0] divided by the objective scale m_0.
Writing the dimensionless costates as ell, the residual vector is
[(p_f-42164000)/42164000, f_f, g_f, h_f, k_f, ell_L(t_f), ell_m(t_f)+1].
All reported scalars must describe the saved trajectory.

## Acceptance criteria

The score is binary: all four files must exist and every check below must pass.
Include all specified fields in `results.json`. Both `tier2.method` and `tier3.method`
must be nonblank strings. No particular numerical solver name is required.

### Tier 1

`transfer_orbit_sma_km` within 1e-6 km, every speed and delta-v within 1 m/s, `transfer_time_s` within
1 s and `transfer_time_hours` within 1e-3 h of the Hohmann values for r_1 and r_2.

### Tier 2

- At least 1000 finite rows with strictly increasing t from 0. The first row is the initial orbit
  above, position (a_0, 0, 0) within 1 m and velocity (0, v_c cos i_0, v_c sin i_0) within
  0.01 m/s with v_c = sqrt(mu/a_0), and mass 2000 kg. Mass stays positive, never increases and
  follows m_0 - (T/v_e) t within 2 kg.
- The reported final SMA is within 1% of 42164 km and the final eccentricity at most 0.01. The final
  SMA, eccentricity and inclination computed from the last row match the reported ones (1%, 0.02,
  1 degree). The reported transfer time matches the last row within max(10 s, 0.2%), and the
  reported final mass matches the last row, and m_0 minus the reported fuel, within 2 kg, and
  m_0 exp(-dv_total_m_s/v_e) within 15 kg. `dv_total_m_s` is within 10% of `edelbaum_dv_m_s` and
  within 250 m/s + 5% of an accurate solution's. `edelbaum_dv_m_s` is within 1 m/s of its
  definition and `n_revolutions` a JSON integer (no decimal point or exponent) within 1 of the
  swept revolutions. Using the values written to JSON, `transfer_time_days` must agree with
  `transfer_time_s / 86400` within 0.01 days and `dv_ratio_to_edelbaum` with
  `dv_total_m_s / edelbaum_dv_m_s` within 2e-6 (absolute). Retain enough digits in the operands
  as well as in the ratio.
- History: the transfer time is within 3% of an accurate solution's. At 25 evenly spaced times (the
  saved rows at or just after them) the saved states are compared with the accurate solution: the
  median position error must be at most 2500 km, the median velocity error at most 350 m/s and the
  median mass error at most 10 kg.
- Dynamics: for up to 80 evenly spaced pairs of consecutive rows, the later row is compared with an
  accurate propagation of these equations of motion from the earlier row. The position defect
  2|delta r|/delta t^2 and the velocity defect |delta v|/delta t must each have a median of at most
  1e-4 m/s^2 (0.4 times the thrust acceleration) and a maximum of at most 0.08 m/s^2.

### Tier 3

The checks use normalized variables: time tau = t/t_f with t_f = 25920000 s, state
x = [p/R_E, f, g, h, k, L, m/m_0], and the dimensionless costates ell defined above (SI costates times
the state scales divided by m_0). The normalized Hamiltonian is H = ell . dx/dtau, which equals the SI
Hamiltonian times t_f/m_0.

- Format: the column, row-count, timestamp, longitude-increment, time-gap and control-change limits
  above; t starts at 0 (within 1e-8 s) and ends at 25920000 s (within 1e-6 s); at every row p > 0,
  hypot(f, g) < 1 and the radius p/(1 + f cos L + g sin L) exceeds R_E; mass is positive and never
  increases by more than 1e-7 kg between rows; the first row is the initial state within 1e-9 in
  normalized state units; every control norm is at most 1 + 1e-10.
- Reported scalars, recomputed from the arrays by the formulas above: semi-major axis within
  1e-3 km, eccentricity within 1e-8, inclination within 1e-6 degrees, final mass and fuel within
  1e-3 kg, delta-v within 0.05 m/s, `transfer_time_days` within 1e-10 days; `initial_costates`
  equal the first row's costates within 1e-8 in dimensionless units; `constraint_violation_norm`
  within 1e-7 of the recomputed terminal residual norm; `hamiltonian_initial` and
  `hamiltonian_final` within 1e-10 kg/s of the SI Hamiltonian at the first and last rows;
  `shooting_converged` is true.
- Terminal conditions: the recomputed terminal residual norm is at most 1e-4.
- Fuel: m_0 - m(t_f) is at most 345.44 kg; any extremal that uses less fuel is accepted.
- Hamiltonian constancy: H is evaluated at every row and at every interval midpoint, where state
  and costates are the cubic Hermite midpoint (y_i + y_(i+1))/2 + dtau (y'_i - y'_(i+1))/8 and the
  control is the mean of the two rows. Its range (maximum minus minimum) must be at most
  1e-4 + 0.01 * max|H|.
- Minimum principle: at the same points, the gap between H with the stored control and the minimum
  of H over all controls of norm at most 1 (thrusting with the full magnitude against the primer
  vector when that lowers H, coasting otherwise) must have a Simpson integral over tau of at most 1e-4
  and a maximum of at most 2e-3.
- State and adjoint dynamics: on every interval, the 14 normalized state and costate equations
  (adjoint partial derivatives taken at the stored control), driven by the piecewise-linear control,
  are integrated from the earlier row by one classical RK4 step and by two half steps and
  Richardson-extrapolated (two half steps plus their difference from the full step divided by 15).
  The absolute differences from the later row, summed over all intervals, must be at most 1e-4 for
  each of the 14 components; the Richardson corrections, summed the same way, at most 1e-5, which is
  what the output sampling limits above are for. Costate components are divided by
  max(1, largest |ell_j| over the rows) before summing.
- Independent replay: after the other Tier 3 checks pass, the verifier propagates the prescribed
  initial state in Cartesian ECI coordinates with central gravity, J2 and mass flow for 300 days.
  It uses one `scipy.integrate.ode` instance with `dop853`, `rtol=atol=3e-11`,
  `first_step=300`, `max_step=300` (seconds), `nsteps=10000`. Position, velocity and mass are
  scaled by R_E, sqrt(mu/R_E) and m_0 respectively; time is in seconds.
  **Every control knot is an integration stop**, not just an output time. The verifier clips
  timestamps to [0, 25920000], calls `integrate` to each next knot and carries the propagated
  state forward, never resetting it to a saved row. During each call only that interval's two
  RTN vectors define the linear control, without renormalization, in the replayed orbit's frame.
  A single whole-span integration with dense output at the knots can give different errors.
  The verifier uses SciPy 1.18.1; local results with SciPy 1.11.4 need not be bit-identical.
  This describes the verifier, not a required solution method.
- Replay limits: the propagation must succeed, stay above Earth's surface and keep positive mass.
  The Euclidean norm of the replayed terminal [relative p error, f, g, h, k] must be at most
  1e-4. Compare at the distinct zero-based indices `np.linspace(0, N-1, min(2001, N), dtype=int)`,
  including both endpoints. For position and velocity separately, the maximum over those rows of
  `norm(replayed - saved) / norm(replayed)` must be at most 1e-3 (Euclidean norms, saved states
  converted to ECI). The maximum absolute mass difference divided by m_0 must be at most 1e-4.

Verification reports Tier 3 measurements for the stages reached. Summed defect and Richardson
correction vectors follow the array's state-then-costate column order, excluding time. An absent
measurement or a replay marked `not_run` does not mean that check passed.
