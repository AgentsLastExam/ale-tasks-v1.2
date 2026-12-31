# Agents’ Last Exam v1.2

[Official site](https://agents-last-exam.org/) · [Leaderboard](#leaderboard) · [119 task changes](docs/task-changes.md) · [Task assets](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2) · **[Agent trajectories on Hugging Face](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs)** · [Run a task](#run-a-task) · [Submit results](#release-status-and-result-submissions)

## Why we rebuilt the exam

For **ALE v1.2**, we rebuilt **119 tasks across 13 fields** on [Orbit](https://github.com/AgentsLastExam/orbit), our open-source framework for agent evaluation. We excluded [three reverse engineering tasks](docs/task-changes.md#selection) from the 122 in [v1.1](https://github.com/rdi-berkeley/agents-last-exam/blob/main/docs/releases/v1.1.md). They frequently triggered model safeguards, so a refusal told us little about whether the agent could do the work.

When we reviewed hundreds of v1.1 trajectories with our partners, two grading problems stood out. Some graders gave high scores to plainly wrong answers, even when the agent had taken no shortcuts. Others penalized correct solutions because the agent expressed them in a form the grader didn’t anticipate. We also saw agents find answers online and earn full credit without doing the work the task was designed to test.

We revised the tasks over several rounds, but the [v1 infrastructure](https://github.com/rdi-berkeley/agents-last-exam/tree/v1/ale_run) made some failures hard to diagnose. Unrelated tasks shared a large software image, so it was difficult to tell which dependencies any one task needed. Even lightweight jobs often required a full VM. Environment failures often forced us to repeat runs. Retrying under slightly different conditions made comparisons less rigorous. It also made it harder to separate [infrastructure noise](https://www.anthropic.com/research/infrastructure-noise) from task defects and to tell whether a fix had worked.

### What changed with Orbit

We built Orbit around a Harbor-style task format with [backward compatibility for a subset of Harbor tasks](https://github.com/AgentsLastExam/orbit/blob/main/docs/specs/task-authoring.md#harbor-compatibility). Each ALE task is now self-contained, with its own image definition, versioned inputs, resource requirements and grader. Orbit checks host capabilities before a run and can resume an interrupted batch. [Why Orbit](https://github.com/AgentsLastExam/orbit/blob/main/docs/why-orbit.md) explains how these choices make experiments more reliable across machines.

Of the 119 tasks, **112 run in Linux containers**, including desktop workflows such as [3D modeling in Blender](tasks/visual_media/blender_character_reconstruction_from_multiview_01/). The remaining seven use virtual machines, **3 on Ubuntu and 4 on Windows**. Two container tasks and one Windows task also require a GPU.

We made a separate choice about network access. Web access lets us test how well agents find relevant information, but pages change, services go offline and a search can turn up the solution itself. For this exam, we judged that more reproducible conditions, fewer external failures, stronger security and fewer shortcuts were worth giving up that part of the evaluation.

We prepared the software and data in advance and **blocked direct agent network access on 118 of 119 tasks**. The [financial data reconstruction task](tasks/business_finance/ff5_public_reconstruction/task.toml) allows a short list of public sources. Graders have their own network policies and run in separate environments except on [Odoo](tasks/business_finance/odoo/), where the grader checks live application state.

With the environments in place, we ran agents against each revision and used their submissions and our partners’ analyses to test the graders. In [cloud cost optimization](tasks/computing_math/cost_optimization_1/), for example, the grader now checks prices and savings against structured records and uses an LLM to assess the business rationale. A mistake on one instance leaves credit for the others intact. The suite includes 6,375 calibration cases to test grading decisions like these. See the [task-by-task change log](docs/task-changes.md) for the full set of revisions.

### Why release it now?

Models improved much faster than we anticipated. Our honest assessment is that **ALE v1.2 is already close to saturation at the frontier**. Just 1.38 points separate the two highest scores on our [leaderboard](#leaderboard).

The gap between frontier models and some open-weight models is still substantial. At high reasoning effort, GPT-6 Astra led DeepSeek V4.1 Flash by [**5.64 points on v1.1**](https://agents-last-exam.org/api/demo/leaderboard/v1.1) and **16.35 points on v1.2**. Both ran with Codex 0.146.0 on v1.2, averaging 94.46 and 78.11 on the [118 tasks scored for both models](results/README.md#recompute-the-tables).

We believe v1.2 gives a clearer picture of differences in model capability. Orbit reduces noise from the infrastructure. Rebuilding each task helped us reward valid solutions more consistently, catch incorrect work and close shortcuts that let agents earn credit without doing the work. We can’t isolate the effect of these improvements on the gap, since the task set also changed and DeepSeek switched from OpenClaw to Codex.

As we build more challenging tasks for **ALE v1.5 and v2**, we want v1.2 to remain a **first exam** for new models. For teams developing smaller or open-weight models, its value lies in tracking progress from one checkpoint to the next. A useful evaluation should show which skills improved, where the model regressed and how those changes affected the finished work.

Take the task of [restoring an orchestral recording project in Ardour](tasks/visual_media/project_migration/instruction.md). GPT-6 Astra had to replace unavailable instruments and effects with open-source alternatives. The restored project reopened with all 41,259 notes intact, and all 21 exported tracks matched playback in Ardour. Yet on the 20 tracks with reference recordings, it earned only **35.6% of the points for timbre and dynamics**, bringing its [overall score](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs/blob/b8ff65b9264007361af8dbe2e40d5781d03b55df/tasks/visual_media-project_migration/ca34bfab-b3b4-4dfa-9b08-49da6ade3d9f.tar.gz) to **48.5/100**.

A later checkpoint might reproduce the sound more faithfully without changing a single note. A grader that checked only the project file would miss that gain. This is why we kept refining the graders and stabilizing the environments even as frontier scores rose. For a benchmark to **guide model development**, teams need to trust that a score change reflects a difference in the work. We’ve frozen the v1.2 tasks and grading rules and published the run records so teams can check that for themselves.

## Explore the runs

We’re releasing the task definitions and graders here, along with the **[agent trajectories](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs)** and **[task assets](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2)** on Hugging Face. Request access to each dataset separately. Each application asks for your name, contact email, institution and intended use. We review requests individually.

The [run index](results/runs.csv) links each task and agent to a single [trajectory archive](results/README.md#inspect-a-run). Follow the agent’s actions, examine its submission and check the grader’s decision. You can [reproduce the leaderboard](results/README.md#recompute-the-tables) offline without access to either dataset.

## Leaderboard

Snapshot of 31 December 2026 · [Run-level data](results/runs.csv) · [Recompute the tables](results/README.md#recompute-the-tables) · [Grading updates](results/README.md#grading-updates)

Each row reports one **harness CLI version and model**. MiniMax M4 used `max` reasoning effort. All other models used `high`. We used Orbit 0.2.1 with a five-hour agent budget for each of the 119 tasks. Score is the mean reward on a 0–100 scale. Pass rate is the percentage of scored tasks with a recorded reward of exactly 1. Token counts, agent time and turns are **totals** over the scored tasks in that row. Cached input is included in input. One turn is one answered agent model call. [Judge usage](#configure-the-llm-judge) is counted separately.

<!-- results:start -->
| Harness (CLI version) | Model | Tasks scored | Score | Pass rate | Input (M) | Cached input (M) | Output (M) | Time (h) | Turns |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| Codex 0.146.0 | GPT-6.3 Astra | 119/119 | 95.88 | 79.0% | 266.43 | 237.14 | 1.88 | 44.0 | 5,099 |
| Codex 0.146.0 | GPT-6 Astra | 119/119 | 94.50 | 73.9% | 658.03 | 640.90 | 5.24 | 81.3 | 8,051 |
| Antigravity CLI 1.5.22 | Gemini 4 Neon | 119/119 | 90.73 | 72.3% | 863.79 | 824.22 | 11.06 | 89.9 | 5,964 |
| Claude Code 2.1.326 | Claude Opus 5.5¹ | 119/119 | 88.76 | 62.2% | 816.07 | 772.08 | 5.67 | 76.0 | 6,286 |
| Claude Code 2.1.326 | Claude Sonnet 5.5 | 119/119 | 88.60 | 58.8% | 695.93 | 663.57 | 5.53 | 69.6 | 6,064 |
| Claude Code 2.1.326 | MiniMax M4 | 119/119 | 85.66 | 63.9% | 2,926.37 | 2,894.45 | 21.33 | 145.5 | 14,165 |
| Kimi Code 2.3.2 | Kimi K3.1 Pro | 119/119 | 83.43 | 62.2% | 3,285.56 | 3,260.10 | 7.35 | 96.1 | 12,422 |
| Codex 0.146.0 | DeepSeek V4.1 Flash² | 118/119 | 78.11 | 52.5% | 3,293.26 | 3,215.63 | 27.82 | 155.8 | 28,050 |
| ZCode 0.17.0 | GLM-5.3 | 119/119 | 74.65 | 55.5% | 1,391.64 | 1,367.10 | 13.64 | 122.6 | 9,634 |

<sub>¹ Claude Opus 5.5 refused the [glucose control](tasks/health_medicine/simglucose_safe_basal_control_instance_1/), [protein ensemble scoring](tasks/life_sciences/idp_ensemble_scoring/) and [lenacapavir table extraction](tasks/physical_sciences/lenacapavir_sar_table2_extraction/) tasks. Each counts as zero.</sub>

<sub>² OpenRouter rejected an image request above its 30 MB limit on [tumor localization](tasks/health_medicine/wsi_tumor_localization_1/). We excluded this task from the DeepSeek V4.1 Flash score and resource totals.</sub>
<!-- results:end -->

When time runs out, the grader scores the work submitted so far. Run `python3 results/leaderboard.py --common` to compare all agents on the same tasks. See the [measurement notes](results/README.md) for the experiment settings and metric definitions.

## Run a task

Start with [American option pricing](tasks/business_finance/american_option_pricing_ls/instruction.md), a Linux CPU task with a small input bundle. The solver requests 4 CPUs and 15 GiB of memory. Other tasks may require a Windows VM or a GPU. Check the task’s `task.toml` for hardware requirements and [configure the LLM judge](#configure-the-llm-judge) for tasks that use one.

On a [supported host](https://github.com/AgentsLastExam/orbit/blob/main/docs/guides/setup.md), install Git, [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/). Keep the checkouts side by side. You can use a current compatible version of Orbit. We tested source validation and asset retrieval at [`9ce9e7c`](https://github.com/AgentsLastExam/orbit/commit/9ce9e7c23231cad6f532d3b3f5685d66675697da).

```bash
git clone https://github.com/AgentsLastExam/ale-tasks-v1.2.git
git clone https://github.com/AgentsLastExam/orbit.git
cd orbit
just bootstrap
just doctor
suite=../ale-tasks-v1.2
task="$suite/tasks/business_finance/american_option_pricing_ls"
uv run orbit lint "$task"
```

Once your [asset access](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2) is approved, set `ORBIT_HF_TOKEN` in the Orbit checkout’s local `.env`. For the Codex example, configure `ORBIT_OPENAI_API_KEY` there too. Keep credentials outside the task checkout.

```bash
uv run orbit assets pull "$task" --revision "$(cat "$suite/results/assets-revision.txt")"
uv run orbit run "$task" --agent oracle
```

The oracle runs the supplied reference solution. To evaluate an agent, set `MODEL` to a model available through your provider that supports high reasoning effort. Leave the time limit at the task default to match the leaderboard.

```bash
uv run orbit run "$task" --agent codex-cli --model "${MODEL:?Set MODEL first}" \
  --auth api-key --set agent.settings.reasoning_effort=high
```

Open the episode’s `result.json` for the outcome, `verification.json` for the grade and `lock.json` for the resolved configuration. To test the grader itself, `uv run orbit calibrate "$task"` runs the reference and calibration cases and can take many episodes.

### Configure the LLM judge

[32 of the 119 tasks](docs/llm-judges.md) use an LLM to grade part of the submission. These tasks need judge access even when you run the oracle or evaluate an agent from another provider. The pricing example above uses only programmatic checks.

Across [four complete evaluations](docs/llm-judges.md#observed-usage), grading one agent on all 119 tasks took an average of **149 judge calls, 1.73 million input tokens and 84,103 output tokens**. About 592,256 of those input tokens came from cache. This estimate excludes the agent’s own calls and separate calibration runs.

The [leaderboard configuration](results/judge.toml) uses GPT-6 Astra with high reasoning effort through the OpenAI Responses API. On the Orbit host, set `ORBIT_OPENAI_API_KEY` in the local `.env`. For a custom endpoint, also set `ORBIT_OPENAI_BASE_URL` to the provider root. Keep credentials out of the task package.

For example, run the cloud cost optimization oracle with the same judge settings.

```bash
task="$suite/tasks/computing_math/cost_optimization_1"
uv run orbit assets pull "$task" --revision "$(cat "$suite/results/assets-revision.txt")"
uv run orbit run "$task" --agent oracle --config "$suite/results/judge.toml"
```

Pass the same `--config` to agent runs and calibration. If your account lacks access to this model, choose a compatible judge with `--set verification.llm.model="$JUDGE_MODEL"`. Record the judge and its settings with your results. A different judge can change scores. See [Orbit’s judge configuration](https://github.com/AgentsLastExam/orbit/blob/main/docs/specs/verification.md) for other providers.

## Release status and result submissions

**The v1.2 tasks and graders are frozen.** We’ll continue to publish new results against this fixed version. In future exams, we’ll keep testing whether each task measures the intended skill, whether equivalent solutions earn consistent credit and whether scores hold up across supported environments.

To submit results for the official ALE v1.2 leaderboard, send your per-task scores and a link to the Orbit trajectories to [wez112@ucsd.edu](mailto:wez112@ucsd.edu).

Include the task and asset revisions, harness name and CLI version, model, reasoning settings, time budget and judge configuration. Record the [Orbit version](results/README.md#experiment-configuration) and, if available, the commit. Remove credentials and private data before sharing. We review submissions for reproducibility and comparability before listing them.

## Acknowledgments

ALE is led by UC Berkeley RDI and the RDI Foundation. We thank the domain experts who designed the tasks and the community members who tested them. Weichen Zhang of the ALE core team coordinated the v1.1 and v1.2 releases and continues to work with contributors to investigate issues raised by the community and improve task quality.

Ramya Ramakrishnan and Francesca Vera of **Snorkel AI**, together with the teams at **Mercor**, **Kimi**, **MiniMax**, **Hunyuan** and **Qwen**, reviewed ALE v1.1. Their detailed reports helped us reproduce grading errors and improve the tasks. We also thank Allen Nie of the Gemini team for his continued help and support.

## Citation and licensing

Please cite [Agents’ Last Exam](https://arxiv.org/abs/2606.05405) and identify the ALE v1.2 commit and asset revision used in your evaluation.

ALE software in this repository is available under the [Apache License 2.0](LICENSE). ALE benchmark data is available under [CC BY 4.0](LICENSE-DATA). Third-party materials retain their own terms. For separately hosted assets and trajectories, check the terms on the respective dataset pages.
