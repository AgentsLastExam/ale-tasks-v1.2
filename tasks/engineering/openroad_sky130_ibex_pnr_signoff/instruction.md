You are working on Linux on an RTL-to-GDSII signoff-closure task for lowRISC ibex on sky130hd.

## Task Root
- `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base`

## Visible Inputs
- Task brief: `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/input/task_instructions.md`
- Starter tree: `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/input/starter_project`
- Workspace helper: `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/software/prepare_workspace.sh`

## What You Should Do
1. Read `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/input/task_instructions.md`.
2. Create a writable workspace by running:
   `bash /media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/software/prepare_workspace.sh`
3. Work only inside `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/output/workspace`.
4. Tune only the allowed files described in the staged task brief.
5. When finished, copy the required deliverables into `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/output`.

## Final Deliverables
- `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/output/config.mk`
- `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/output/JOURNAL.md`
- `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/output/flow/logs/sky130hd/ibex/base/config.mk.pass*` if any completed pass exists
- `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/output/flow/logs/sky130hd/ibex/base/pass*.stamp` if any completed pass exists

You have 5 hours in total. Only what is in `output/` when the time runs out is evaluated, so put a working `config.mk` and journal there as soon as you have one and update them as you improve.

The evaluator rebuilds your final `config.mk` twice from clean copies of the starter project on a machine like this one: once as submitted, and once with a different routing seed and the detailed-routing perturbation turned on (`OR_SEED=20260417 OR_K=1.0` on the make command line; `OR_SEED` alone does not change the route). Each rebuild is stopped after 3 hours, and what it has produced by then is scored. Both rebuilds must meet the targets in `SPEC.md`; an LVS verdict of mismatch in the as-submitted rebuild fails signoff and caps the score at half. The completed passes and `JOURNAL.md` are checked against your snapshots as the task brief describes.

`config.mk` is read as data and never executed. Every line that is not blank or a comment must be `export NAME = value` (`=`, `:=` or `?=`; a trailing backslash continues a line), where NAME is one of the seven frozen lines, kept as in the starter, or a variable listed in `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/input/starter_project/allowed_variables.txt`, and every value is a literal (words of letters, digits and `_ . , + - *`) or empty; `ADDER_MAP_FILE` and `FASTROUTE_TCL` may also name their platform file, as the starter does for `ADDER_MAP_FILE`. A `config.mk` with anything else (another variable, `include`, `override`, conditionals, Make functions or `$(...)` references) scores 0.

The machine has 4 CPUs, 15 GB of memory and 30 GB of disk, with no network access and no sudo. OpenROAD-flow-scripts is installed natively in `/OpenROAD-flow-scripts`; `openroad`, `sta`, `yosys` and `klayout` are on PATH, and `./run_flow.sh run` in the workspace runs the whole flow. The flow-variable reference is `/OpenROAD-flow-scripts/docs/user/FlowVariables.md`.

Do not modify files under `/media/user/data/agenthle/engineering/openroad_sky130_ibex_pnr_signoff/base/input`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
