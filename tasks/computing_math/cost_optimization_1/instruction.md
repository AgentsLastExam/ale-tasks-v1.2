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
- `current_config` and `recommended_config` may be strings or JSON objects. For an EC2 downsize, `recommended_config` names the target instance type as written in the pricing table (for example `m5.large`), and no instance type other than the current one.
- In `executive_summary`, `total_current_cost` is the sum of the current monthly costs of all resources analyzed: every resource in `resource_usage.csv` and the dashboard-only resources.
- `savings_summary.csv` has one row per recommendation, with the same `resource_id`, `action` and amounts as `optimization_report.json`.
- Amounts are checked to within $1 ($0.50 between the two files, `total_current_cost` to the cent) and `savings_percentage` to within 0.5 percentage points.

## Environment
- Treat `/media/user/data/agenthle/computing_math/cost_optimization_1/base/input` as read-only.
- Use `/media/user/data/agenthle/computing_math/cost_optimization_1/base/software/python_cost_optimization.sh` if you want a task-local Python environment with pandas (it runs the system `python`, which has the lockfile's pandas 2.3.3).
- Write final deliverables only under `/media/user/data/agenthle/computing_math/cost_optimization_1/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
