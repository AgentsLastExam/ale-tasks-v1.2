"""Score variant 1 with the unchanged v1.1 LTspice evaluation helpers."""
from pathlib import Path
from types import SimpleNamespace

from ale_verify import CheckResult, Verification
from v11_eval import (
    analyze_raw_output,
    check_capacitor_placement,
    check_feedback_resistor_value,
    check_rload_value,
    check_tran_directive,
    check_voltage_source_value,
)

OUTPUT = Path(r'C:\Users\User\Analog_Active\Analog_Active_v1\output')
CONFIG = SimpleNamespace(
    INPUT_VOLTAGE=5.0, FEEDBACK_R_TARGET=6650.0, FEEDBACK_R_TOL=0.1,
    LOAD_R_TARGET=0.15, LOAD_R_TOL=0.01, OUTPUT_V_TARGET=1.5,
    OUTPUT_V_TOL=0.05, RIPPLE_MAX_MV=30.0, LOAD_I_TARGET=10.0,
    LOAD_I_TOL=0.10, MEAS_START_MS=0.7, MEAS_END_MS=1.0,
)


def _read_optional(path):
    try:
        return path.read_bytes()
    except Exception:
        return None


def score_files(asc_bytes, raw_bytes):
    """Keep the release's additive weights and voltage gate in their original order."""
    asc = asc_bytes.decode('latin-1') if asc_bytes else None
    score = 0.0
    if asc and check_voltage_source_value(asc, CONFIG):
        score += 0.10
    if asc and check_feedback_resistor_value(asc, CONFIG):
        score += 0.10
    if asc and check_rload_value(asc, CONFIG):
        score += 0.10
    if asc and check_capacitor_placement(asc):
        score += 0.10
    tran_ok = bool(asc and check_tran_directive(asc, CONFIG))
    raw = raw_bytes if raw_bytes and len(raw_bytes) > 100 else None
    if tran_ok and raw:
        score += 0.10
    if not raw:
        return score
    results = analyze_raw_output(raw, CONFIG)
    voltage = results['output_voltage']
    if voltage['value'] is not None and voltage['pass']:
        score += 0.20
        ripple = results['output_ripple']
        if ripple['value_mv'] is not None and ripple['pass']:
            score += 0.15
        current = results['load_current']
        if current['value'] is not None and current['pass']:
            score += 0.15
    return score


def main():
    score = score_files(_read_optional(OUTPUT / 'circuit.asc'),
                        _read_optional(OUTPUT / 'circuit.raw'))
    verification = Verification()
    verification.check('v1_1_score', CheckResult(score))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
