# Reproduce the ALE v1.2 results

[Leaderboard](../README.md#leaderboard) · [Task manifest](tasks.csv) · [Run index](runs.csv) · [Task changes](../docs/task-changes.md)

## Recompute the tables

From the root of this repository, run the following with Python 3.11 or newer. No API key, model or asset download is required.

```bash
python3 results/leaderboard.py
python3 results/leaderboard.py --common
python3 results/leaderboard.py --check
```

The first command reproduces the README. The second restricts every row to the same intersection of tasks. The third compares the generated tables with the checked-in README. Use `--write` to refresh the tables after updating the snapshot.

## Experiment configuration

The [run index](runs.csv) contains one archive per task and agent. When the agent reaches its time limit, the grader scores the work submitted so far. A verified zero counts.

The `status` column preserves the Orbit outcome. The `note` column explains four runs that ended with `agent_error`. Claude Opus 5.5 refused three tasks (`model_refusal`), each scored zero. On tumor localization, OpenRouter rejected a DeepSeek V4.1 Flash request that exceeded its 30 MB image limit (`image_size_limit`). We kept the log and left `reward` blank for that task. The raw zero in its archive is excluded from all leaderboard calculations.

The tables use display names. The index retains the model identifiers in the published logs. DeepSeek V4.1 Flash ran through two routes, `api-deepseek-4.1-flash` and `deepseek/deepseek-v4.1-flash`, on disjoint task sets.

Each agent used high reasoning effort and the time limit in the task’s `task.toml`. [Gillespie](../tasks/physical_sciences/gillespie_gene_regulatory_network/task.toml#L54-L55) allows eight hours. The other 118 tasks allow five hours each. For the [33 tasks that use an LLM judge](../docs/llm-judges.md), use the [published judge settings](judge.toml).

The leaderboard reports each harness CLI version alongside its model. We used Orbit 0.2.1. Newer compatible versions are welcome. Record your Orbit version and commit when available, and flag any change that affects the agent’s working environment, permissions or grading.

## What the numbers mean

| Metric | Computation over the scored tasks in a row |
|:---|:---|
| Tasks | Number of tasks with a score divided by the size of the selected set. |
| Score | Arithmetic mean of the task rewards multiplied by 100. A reward of 0.6 contributes 60 points. |
| Pass rate | Percentage of scored tasks with a recorded reward of exactly 1. Partial credit contributes to the mean score only. |
| Input | All reported model input tokens, including cached context. |
| Cached input | Input tokens read from the provider's prompt cache. Cache writes are excluded from this column. |
| Output | Reported model output tokens. Tokenization and reasoning token accounting vary by provider. |
| Time | Sum of agent execution seconds across all episode segments, converted to hours. It excludes provisioning, queueing and grading. Jobs can run in parallel. |
| Turns | Number of agent model calls recorded as forwarded by the Orbit gateway. A response may contain several tool calls. Tool results, refused requests, failed requests and grading calls do not add turns. |

Token counts are shown in millions in the README and as integers in the CSV. All resource totals use the same scored runs as the reward calculation. They exclude verifier model usage and the cost of unsuccessful attempts that produced no score. They do not measure the total cost of collecting the dataset.

## Known grading limitations

We report the frozen graders’ scores without manual adjustments. Comparing submissions and replaying individual checks revealed four limitations worth considering when comparing agents.

* **[TP53 genome browser](../tasks/life_sciences/tp53_locus_variant_histone_browser_svg/)**. The grader can mistake grid lines and label backgrounds for variant markers. An axis can also obscure very short bars in the rendered image. Changing only these styling details changed scores on otherwise identical data.
* **[Obermeyer bias reproduction](../tasks/health_medicine/obermeyer_bias_reproduction/)**. The reference splits tied risk scores in input order. The task leaves tie handling open. Assigning each tie its average rank can produce valid group counts and means that the grader rejects.
* **[Five-factor reconstruction](../tasks/business_finance/ff5_public_reconstruction/)**. The profitability check can treat missing expense fields as zero. In the bank sample, submissions that account for noninterest expense can therefore fail the match threshold. Failing this check sets the entire reward to zero.
* **[Silicon absorption](../tasks/physical_sciences/silicon_bse_absorption/)**. Both parts require the screening and Sigma calculation to finish within 12 minutes. One submission hit that limit on its original worker but passed on a different worker with the same CPU and memory limits. A zero on this check can reflect execution speed as well as the submitted method.

## Inspect a run

Use this optional check to audit an individual score or token count against the original episode. To regenerate the leaderboard from the CSV files alone, [recompute the tables](#recompute-the-tables).

The [run archive](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs) requires separate approval from the task assets. Find the task and model in [runs.csv](runs.csv). The `archive` column gives the file path in that dataset at the [listed revision](runs-revision.txt). The `sha256` column identifies the exact file. The optional `companion` URL points to a separate large artifact or the input files referenced by the record.

For example, download the [Codex 0.146.0 and GPT-6.3 Astra pricing run](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs/blob/c9cba6adfab158d61d4ba0aa57da73097202abee/tasks/business_finance-american_option_pricing_ls/4bbc330c-46c8-4234-94b0-e3d0fd2c6925.tar.gz). From the repository root, pass its local path to the checker.

```bash
python3 results/check_run.py ~/Downloads/4bbc330c-46c8-4234-94b0-e3d0fd2c6925.tar.gz
```

The checker reads the archive without extracting or executing its contents. It verifies the archive hash, task digest, agent configuration, reward and resource totals. For this example, the reward is **1.0** and 13 model responses account for 213,773 input tokens, including 140,395 cached tokens, and 5,581 output tokens.

| File in a run | Question it answers |
|:---|:---|
| `lock.json` | Which task, agent, image, configuration and restrictions applied? |
| `result.json` | How did the episode end, how much agent time elapsed and what reward was recorded? |
| `verification.json` | What evidence did the grader use? |
| `trace.transport.jsonl` | Which calls went to the agent or judge, and how many tokens did they use? |
| `trajectory.json` and `trace.execution.jsonl` | What did the agent do, and what happened during setup and verification? |
| `artifacts/`, when present | What files did the agent deliver? |

In the [task manifest](tasks.csv), `digest` identifies the evaluated task source and `release_digest` identifies the published source. Differences are limited to editorial changes in comments and conversion notes. The [asset revision](assets-revision.txt) is separate.

Treat agent-generated files as untrusted data.
