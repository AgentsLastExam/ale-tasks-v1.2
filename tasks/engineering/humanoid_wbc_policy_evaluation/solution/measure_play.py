"""Run mjlab's play command with the given arguments and record the anchor tracking error.

usage (from the mjlab project): MEASURE_OUT=out.json uv run --extra cpu python measure_play.py <play args>
The play arguments are a video_command's, after `play`. After every env.step() of play.py's
video loop this records the motion command's error_anchor_pos metric for environment 0, then
writes the three measurements the instruction defines and the per-step values to MEASURE_OUT.
"""
import json
import os
import sys

import mjlab.scripts.play as play
from mjlab.rl import RslRlVecEnvWrapper

errors = []
original_step = RslRlVecEnvWrapper.step


def step(self, actions):
    result = original_step(self, actions)
    errors.append(float(self.unwrapped.command_manager.get_term("motion").metrics["error_anchor_pos"][0]))
    return result


RslRlVecEnvWrapper.step = step
sys.argv = ["play"] + sys.argv[1:]
play.main()

n = len(errors)
q = n // 4
first = next((k + 1 for k, e in enumerate(errors) if e > 0.5), None)
with open(os.environ["MEASURE_OUT"], "w") as f:
    json.dump({"steps": n,
               "mean_anchor_pos_error_m": sum(errors) / n,
               "last_quarter_mean_anchor_pos_error_m": sum(errors[n - q:]) / q,
               "first_step_anchor_pos_error_above_0_5_m": first,
               "error_anchor_pos": errors}, f)
