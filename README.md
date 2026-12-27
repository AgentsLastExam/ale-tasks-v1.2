# Agents’ Last Exam v1.2

[Official site](https://agents-last-exam.org/) · [Leaderboard](#leaderboard) · [119 task changes](docs/task-changes.md) · [Task assets](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2) · **[Agent trajectories on Hugging Face](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs)** · [Run a task](#run-a-task) · [Submit results](#release-status-and-result-submissions)

## Why we rebuilt the exam

For **ALE v1.2**, we rebuilt **119 tasks across 13 fields** on [Orbit](https://github.com/AgentsLastExam/orbit), our open-source framework for agent evaluation. We excluded [three reverse engineering tasks](docs/task-changes.md#selection) from the 122 in [v1.1](https://github.com/rdi-berkeley/agents-last-exam/blob/main/docs/releases/v1.1.md). They frequently triggered model safeguards, so a refusal told us little about whether the agent could do the work.

When we reviewed hundreds of v1.1 trajectories with our partners, two grading problems stood out. Some graders gave high scores to plainly wrong answers, even when the agent had taken no shortcuts. Others penalized correct solutions because the agent expressed them in a form the grader didn’t anticipate. We also saw agents find answers online and earn full credit without doing the work the task was designed to test.

We revised the tasks over several rounds, but the [v1 infrastructure](https://github.com/rdi-berkeley/agents-last-exam/tree/v1/ale_run) made some failures hard to diagnose. Unrelated tasks shared a large software image, so it was difficult to tell which dependencies any one task needed. Even lightweight jobs often required a full VM. Environment failures often forced us to repeat runs. Retrying under slightly different conditions made comparisons less rigorous. It also made it harder to separate [infrastructure noise](https://www.anthropic.com/research/infrastructure-noise) from task defects and to tell whether a fix had worked.

### What changed with Orbit

We built Orbit around a Harbor-style task format with [backward compatibility for a subset of Harbor tasks](https://github.com/AgentsLastExam/orbit/blob/main/docs/specs/task-authoring.md#harbor-compatibility). Each ALE task is now self-contained, with its own image definition, versioned inputs, resource requirements and grader. Lightweight tasks can run in containers, while desktop tasks can request a VM. Orbit checks host capabilities before a run and can resume an interrupted batch. [Why Orbit](https://github.com/AgentsLastExam/orbit/blob/main/docs/why-orbit.md) explains how these choices make experiments more reliable across machines.

We made a separate choice about network access. Web access lets us test how well agents find relevant information, but pages change, services go offline and a search can turn up the solution itself. For this exam, we judged that more reproducible conditions, fewer external failures, stronger security and fewer shortcuts were worth giving up that part of the evaluation.

We prepared the software and data in advance and **blocked direct agent network access on 118 of 119 tasks**. The [financial data reconstruction task](tasks/business_finance/ff5_public_reconstruction/task.toml) allows a short list of public sources. Graders have their own network policies and run in separate environments except on [Odoo](tasks/business_finance/odoo/), where the grader checks live application state.

With the environments in place, we ran agents against each revision and used their submissions and our partners’ analyses to test the graders. In [cloud cost optimization](tasks/computing_math/cost_optimization_1/), for example, the grader now checks prices and savings against structured records and uses an LLM to assess the business rationale. A mistake on one instance leaves credit for the others intact. The suite includes 6,372 calibration cases to test grading decisions like these. See the [task-by-task change log](docs/task-changes.md) for the full set of revisions.

### Why release it now?

Agents improved much faster than we anticipated. Our honest assessment is that **ALE v1.2 is already close to saturation at the frontier**. With scores approaching the ceiling, this exam has limited room to distinguish the strongest systems.

As we build more challenging problems for **ALE v1.5 and v2**, we want v1.2 to serve a different purpose. For teams developing smaller models or testing a new agent harness, it can be a **first exam** that shows which workflows an agent can complete and where it still needs help.

Consider what a high score can hide. Codex 0.146.0 with GPT-6 Astra averaged 93.49 out of 100, yet earned partial credit on 31 of the 119 tasks. On [Kubernetes migration](tasks/computing_math/k8s_migration_1/instruction.md), it scored **96/100**. The application passed all eight functional checks, but the CI/CD workflow failed the deployment and verification checks. A team working on that agent would know exactly which part of the workflow to investigate.

That’s why we kept refining the tasks even as frontier scores rose. If teams are going to use a few lost points to guide their next experiment, they need to trust what those points mean and be able to inspect the evidence themselves.

## Explore the runs

We’re releasing the task definitions and graders here, along with the **[agent trajectories](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs)** and **[task assets](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2)** on Hugging Face. Request access to each dataset separately. Each application asks for your name, contact email, institution and intended use. We review requests individually.

The [run index](results/runs.csv) links each task and agent to a single [trajectory archive](results/README.md#inspect-a-run). Follow the agent’s actions, examine its submission and check the grader’s decision. You can [reproduce the leaderboard](results/README.md#recompute-the-tables) offline without access to either dataset.

## Leaderboard

Snapshot of 27 December 2026 · [Run-level data](results/runs.csv) · [Recompute the tables](results/README.md#recompute-the-tables) · [Known grading limitations](results/README.md#known-grading-limitations)

Each row reports one **harness CLI version and model** at high reasoning effort. We used Orbit 0.2.1 and each task’s own time limit, five hours for 118 tasks and eight hours for [Gillespie](tasks/physical_sciences/gillespie_gene_regulatory_network/environment/overrides/input/problem_spec.md#compute-budget). Score is the mean reward on a 0–100 scale. Pass rate is the percentage of scored tasks with a recorded reward of exactly 1. Token counts, agent time and turns are **totals** over the scored tasks in that row. Cached input is included in input. One turn is one answered agent model call. [Judge usage](#configure-the-llm-judge) is counted separately.

<!-- results:start -->
| Harness (CLI version) | Model | Tasks scored | Score | Pass rate | Input (M) | Cached input (M) | Output (M) | Time (h) | Turns |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| Codex 0.146.0 | GPT-6.3 Astra | 119/119 | 95.72 | 78.2% | 265.24 | 235.96 | 1.88 | 44.0 | 5,086 |
| Codex 0.146.0 | GPT-6 Astra | 119/119 | 93.49 | 72.3% | 647.06 | 630.28 | 5.18 | 81.0 | 7,939 |
| Claude Code 2.1.326 | Claude Sonnet 5.5 | 119/119 | 88.72 | 58.8% | 714.00 | 681.59 | 5.58 | 71.3 | 6,150 |
| Claude Code 2.1.326 | Claude Opus 5.5¹ | 119/119 | 87.25 | 60.5% | 821.79 | 779.05 | 5.70 | 75.8 | 6,310 |
| Kimi Code 2.3.2 | Kimi K3.1 Pro | 119/119 | 83.42 | 62.2% | 3,246.14 | 3,220.15 | 7.24 | 98.4 | 12,286 |
| Codex 0.146.0 | DeepSeek V4.1 Flash² | 118/119 | 76.67 | 51.7% | 3,216.10 | 3,139.84 | 26.98 | 156.2 | 27,434 |
| ZCode 0.17.0 | GLM-5.3 | 119/119 | 75.45 | 55.5% | 1,477.97 | 1,453.13 | 13.79 | 123.0 | 9,880 |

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

[33 of the 119 tasks](docs/llm-judges.md) use an LLM to grade part of the submission. These tasks need judge access even when you run the oracle or evaluate an agent from another provider. The pricing example above uses only programmatic checks.

Across [four complete evaluations](docs/llm-judges.md#observed-usage), grading one agent on all 119 tasks took an average of **182 judge calls, 2.18 million input tokens and 88,000 output tokens**. About 712,000 of those input tokens came from cache. This estimate excludes the agent’s own calls and separate calibration runs.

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

Ramya Ramakrishnan and Francesca Vera of **Snorkel AI**, together with the teams at **Mercor**, **Kimi**, **MiniMax**, **Hunyuan** and **Qwen**, provided detailed reviews of ALE v1.1. Their analyses and recommendations helped us reproduce grading errors and improve the tasks. We also thank Allen Nie of the Gemini team for his continued help and support.

## Citation and licensing

Please cite [Agents’ Last Exam](https://arxiv.org/abs/2606.05405) and identify the ALE v1.2 commit and asset revision used in your evaluation.

ALE software in this repository is available under the [Apache License 2.0](LICENSE). ALE benchmark data is available under [CC BY 4.0](LICENSE-DATA). Third-party materials retain their own terms. For separately hosted assets and trajectories, check the terms on the respective dataset pages.
