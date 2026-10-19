"""CGM-only basal control for preclinical SimGlucose experiments.

No simulator imports, patient parameters, meal information, files, or network
access are used. This is not a clinically validated insulin-dosing device.
"""

from collections import deque
import math


class SubmissionController:
    """Trend feedback with a slowly adapted baseline and two insulin memories."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._glucose = deque(maxlen=6)
        self._baseline = 0.008
        self._insulin_fast = 0.008
        self._insulin_slow = 0.008
        self._previous_action = 0.008

    def act(self, obs):
        glucose = float(obs.cgm_mgdl)
        dt = float(obs.sample_time_minutes)
        lower = float(obs.action_min_u_per_min)
        upper = float(obs.action_max_u_per_min)

        decay = math.exp(-dt / 55.0)
        previous_fast = self._insulin_fast
        self._insulin_fast = (
            decay * self._insulin_fast + (1.0 - decay) * self._previous_action
        )
        self._insulin_slow = (
            decay * self._insulin_slow + (1.0 - decay) * previous_fast
        )

        if not math.isfinite(glucose):
            self._glucose.clear()
            self._previous_action = lower
            return float(lower)

        self._glucose.append(glucose)
        n = len(self._glucose)
        slope = 0.0
        if n > 1:
            center = (n - 1) / 2.0
            slope = sum((i - center) * g for i, g in enumerate(self._glucose))
            slope /= dt * sum((i - center) ** 2 for i in range(n))
        slope = max(-4.0, min(4.0, slope))

        error = glucose - 140.0
        integral_error = max(-80.0, min(100.0, error + 90.0 * slope))
        self._baseline += 0.00000012 * dt * integral_error
        self._baseline = max(0.001, min(0.035, self._baseline))

        horizon = 90.0 if slope < 0.0 else 60.0
        command = self._baseline + 0.001 * (error + horizon * slope)

        # Both memories retain prior commands while their effects are delayed.
        excess = self._insulin_fast + self._insulin_slow - 2.0 * self._baseline
        command -= 12.0 * excess

        predicted_low = glucose + 60.0 * min(slope, 0.0)
        taper = max(0.0, min(1.0, (predicted_low - 90.0) / 35.0))
        command *= taper
        if glucose < 90.0:
            command = 0.0

        command = max(lower, min(upper, 0.15, command))
        self._previous_action = command
        return float(command)


def build_controller():
    return SubmissionController()
