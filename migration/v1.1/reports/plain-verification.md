# Plain verification result migration

This update follows [ALE #40](https://github.com/AgentsLastExam/ale/pull/40). It changes all 119 active v1.1 verifier entrypoints and six existing demos to one JSON object with top-level `overall`. Additional task measurements, diagnostics and Judge assessments are ordinary nested data. Only `overall` determines the episode score.

Judge calls return dictionaries through `ale_verify.judge`; scoring happens in the task program, with no SDK scoring callback. Existing task rubric choices and arithmetic are retained as ordinary Python. Task-specific fallback behavior, including skeletal animation's machine-score fallback, remains task code. Independent Judge logs retain failed attempts even when a task uses that fallback. Large valid diagnostics are preserved; tasks that previously tolerated non-finite scorer diagnostics still omit those invalid diagnostics without changing their score.

Copied original scoring modules, Dockerfiles, image references, assets and oracle programs are unchanged. Current local probes read the new direct result. `historical-artifact-probes/` remains archived evidence tied to its original engine/protocol; it has not been requalified by this update.

## Checks

- All 119 changed verifier entrypoints compile and pass undefined-name checks.
- 129 task-contract/artifact-selection/VM-entry tests pass, including loading every active manifest with the new engine.
- The 17 affected task test files produce 32 passes and 9 explicit skips against frozen v1.1 commit `c53bb8d57a8cb456db207377a9901bcefb364ec1`. Skips require unstaged reference assets or a private gold PCB. Tests run separately to avoid collisions between task-local module names.
- Five synthetic probes pass: building early/positive gates, QM9 payload parsing, AR 300/1500 score composition and failure order, EGT710 oversized/error payloads, and OpenROAD normal/nonfinite/large diagnostics.
- No copied original scorer module changed. AST/source review preserves original scoring helpers.

These checks qualify the result/API conversion; they do not replace complete image/oracle/agent reruns. No new private assets, task images, live Judge calls or Windows/QEMU task qualification were produced here. The broader task migration remains a draft.
