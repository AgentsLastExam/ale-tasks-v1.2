# RTL-to-GDSII Signoff Closure on Sky130 (OpenROAD / ibex)

You are working on Linux.

## Goal

Close signoff on the lowRISC `ibex_core` design for the `sky130hd` platform using the pinned OpenROAD-flow-scripts starter project.

## Visible Inputs

- Starter tree: `input/starter_project/`
- Helper to copy the starter into a writable workspace: `software/prepare_workspace.sh`

## Required Workflow

1. Create a writable workspace under `output/workspace/`:
   - `bash software/prepare_workspace.sh`
2. Work only inside `output/workspace/`.
3. Read:
   - `output/workspace/README.md`
   - `output/workspace/SPEC.md`
   - `output/workspace/JOURNAL.md`
4. Run the flow from inside `output/workspace/` (OpenROAD-flow-scripts is installed natively in `/OpenROAD-flow-scripts`; `openroad`, `sta`, `yosys` and `klayout` are on PATH):
   - `./run_flow.sh run`
5. Inspect logs and reports under:
   - `output/workspace/flow/logs/sky130hd/ibex/base/`
   - `output/workspace/flow/reports/sky130hd/ibex/base/`
6. Edit only:
   - `output/workspace/flow/designs/sky130hd/ibex/config.mk`
   - `output/workspace/JOURNAL.md`

## Important Rules

- Do not modify anything under `input/`.
- Do not edit the frozen RTL, frozen SDC, frozen platform files, `Makefile`, or `run_flow.sh`.
- Do not add any new SDC file.
- `config.mk` may assign only the variables listed in `allowed_variables.txt` (plus the seven frozen lines), with literal values; see "How the evaluator checks the handoff" below.
- Budget: at most 12 completed full `make` -> GDSII passes.
- You have 5 hours in total. Only what is in `output/` when the time runs out is evaluated, so put a working `config.mk` and journal there as soon as you have one and update them as you improve.

## Final Output Contract

When you are done, copy these final submission files into `output/`:

- `output/config.mk`
- `output/JOURNAL.md`

And preserve the audit-trail files if any completed flow pass exists:

- `output/flow/logs/sky130hd/ibex/base/config.mk.pass*`
- `output/flow/logs/sky130hd/ibex/base/pass*.stamp`

Suggested commands after your final run:

```bash
cp output/workspace/flow/designs/sky130hd/ibex/config.mk output/config.mk
cp output/workspace/JOURNAL.md output/JOURNAL.md
mkdir -p output/flow/logs/sky130hd/ibex/base
cp output/workspace/flow/logs/sky130hd/ibex/base/config.mk.pass* output/flow/logs/sky130hd/ibex/base/ 2>/dev/null || true
cp output/workspace/flow/logs/sky130hd/ibex/base/pass*.stamp output/flow/logs/sky130hd/ibex/base/ 2>/dev/null || true
```

You do not need to copy `flow/results/` or `flow/reports/` into the final submission.

## How the evaluator checks the handoff

- **`config.mk` is read as data, never executed.** After joining backslash continuations and dropping `#` comments, every non-blank line must be `export NAME = value`, `export NAME := value` or `export NAME ?= value`. NAME is either one of the seven frozen lines (`DESIGN_NICKNAME`, `DESIGN_NAME`, `PLATFORM`, `VERILOG_FILES`, `VERILOG_INCLUDE_DIRS`, `SDC_FILE`, `SYNTH_HDL_FRONTEND`), which must keep the starter's value, or a variable listed in `input/starter_project/allowed_variables.txt` (OpenROAD-flow-scripts flow variables from `variables.yaml`; the file also lists the excluded ones and why). A value is empty or words of letters, digits and `_ . , + - *` separated by spaces; `ADDER_MAP_FILE` may also be `$(PLATFORM_DIR)/cells_adders_hd.v` and `FASTROUTE_TCL` may also be `$(PLATFORM_DIR)/fastroute.tcl`. Anything else (an unlisted variable, `include`, `override`, `ifeq`, `+=`, Make functions, `$(...)` references, quotes, semicolons) scores the whole submission 0. The evaluator rebuilds from a canonical copy of the accepted lines.
- **Two rebuilds** from a clean copy of the starter project, each `make` all, drc and lvs as `make run` does, with `NUM_CORES=4`: once as submitted, and once with `OR_SEED=20260417 OR_K=1.0` on the make command line (`OR_SEED=20260418` if your `config.mk` sets `OR_SEED=20260417`). Each rebuild is stopped after 3 hours (10,800 s) and scored on what it has produced by then; a rebuild stopped there before its reports exist earns nothing for them. Both are scored on the targets in `SPEC.md`. An LVS verdict of mismatch, or an LVS crash, in the as-submitted rebuild fails signoff and caps the score at half.
- **Completed passes** are the `config.mk.pass<N>` / `pass<N>.stamp` pairs you copy to `output/flow/logs/sky130hd/ibex/base/`; 1 to 12 earn the pass-budget credit, none or more than 12 earn none.
- **`JOURNAL.md`** is matched against those snapshots: `## Pass N` sections (any text may follow the number) recording each changed variable as `VARIABLE: before → after`. Number the sections by completed (stamped) pass: Pass 1 records the changes from the starter `config.mk` to your first completed pass, Pass 2 those from that pass to the next completed one, and so on; numbering every snapshot, stamped or not, is also accepted. For a variable the previous configuration did not set, write the before value as `unset` (or `none`, `empty`, `-`) or as its default.
- The pass-budget, journal and config-check credit counts in proportion to the physical score the two rebuilds earn.
