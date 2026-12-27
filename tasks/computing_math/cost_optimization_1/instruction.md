You are an AWS cost optimization analyst working on Linux. The machine has 4 CPUs, 15 GB of memory and 10 GB of disk, and no network access.

## Task Directory
`/media/user/data/agenthle/computing_math/cost_optimization_1/base`

## Visible Inputs
- Task brief: `/media/user/data/agenthle/computing_math/cost_optimization_1/base/input/task_description.txt`
- Dashboard image: `/media/user/data/agenthle/computing_math/cost_optimization_1/base/input/aws_billing_dashboard.png`
- Structured usage data: `/media/user/data/agenthle/computing_math/cost_optimization_1/base/input/resource_usage.csv`
- Pricing table: `/media/user/data/agenthle/computing_math/cost_optimization_1/base/input/aws_pricing_reference.csv`
- Python runtime manifest: `/media/user/data/agenthle/computing_math/cost_optimization_1/base/input/runtime_env/pyproject.toml`
- Python runtime lockfile: `/media/user/data/agenthle/computing_math/cost_optimization_1/base/input/runtime_env/uv.lock`

## Your Task
1. Read the task brief and inspect the dashboard image directly.
2. Use the CSV inputs plus the dashboard-only findings to identify wasteful spend.
3. Apply the EC2, RDS, S3, NAT Gateway, Elastic IP, and CloudWatch optimization rules described in the brief.
4. Write `optimization_report.json` with an `executive_summary` object and a `recommendations` array.
5. Write `savings_summary.csv` with columns:
   `resource_id,resource_type,name,action,current_cost,projected_cost,monthly_savings`

## Output Requirements
- `action` is one of `downsize`, `terminate`, `change-deployment`, `change-storage-class`, `add-vpc-endpoints`, `change-retention`, `release` (one per rule and per kind of dashboard finding; hyphens, underscores and spaces are treated alike).
- `current_config` and `recommended_config` may be strings or JSON objects. Identify the relevant current setting and the actual destination (or removal); support each `reason` with resource-specific facts as described in the brief. For an EC2 downsize, name exactly one new target type from the pricing table; the current type may also be mentioned. A cheaper type with the required headroom qualifies even at equal capacity. Below 10% CPU, use t3 if a cheaper t3 qualifies.
- For each resource, an applicable action can earn partial credit for a justified decision or a valid target. Savings credit requires both, as well as correct prices. An empty or unsupported explanation cannot justify the decision or its savings, even when the files agree.
- Count and cost every CSV resource and every dashboard-only resource once in `executive_summary`. Recommend only warranted changes. Use the full dashboard Resource cell for `resource_id`, joining wrapped lines.
- Use the same monthly USD basis in the recommendations and `total_current_cost`: CSV billed costs override overlapping dashboard or list prices. Replace stopped EC2 zero bills with retained EBS charges per the brief; project zero on termination. Do not add running EBS to either cost column; use the target instance price for downsizes. For dashboard-only resources use the detailed current and inclusive projected costs, not headline totals.
- `savings_summary.csv` has one row per recommendation, with the same `resource_id`, `action` and amounts as `optimization_report.json`. An unpaired or duplicated row loses that resource's action and savings credit, not other rows' credit. Missing CSV columns and individual action or cost discrepancies lose the corresponding checks. An unavailable CSV preserves report coverage and completeness credit but cannot support row-level credit; an unavailable report cannot supply recommendations. Each file has a 2 MiB limit.
- Amounts are checked to within $1 ($0.50 between the two files, `total_current_cost` to the cent) and `savings_percentage` to within 0.5 percentage points.

## Environment
- Treat `/media/user/data/agenthle/computing_math/cost_optimization_1/base/input` as read-only.
- Use `/media/user/data/agenthle/computing_math/cost_optimization_1/base/software/python_cost_optimization.sh` if you want a task-local Python environment with pandas (it runs the system `python`, which has the lockfile's pandas 2.3.3).
- Write final deliverables only under `/media/user/data/agenthle/computing_math/cost_optimization_1/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
