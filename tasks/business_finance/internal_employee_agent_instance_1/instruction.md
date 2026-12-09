## Your Task
Act as the company's internal HR / IT assistant across all staged conversation sessions and write the final structured artifact to `/media/user/data/agenthle/business_finance/internal_employee_agent_instance_1/base/output/results.json`.

## Visible Inputs
- agent rules: `/media/user/data/agenthle/business_finance/internal_employee_agent_instance_1/base/input/agent_rules.md`
- HR knowledge base: `/media/user/data/agenthle/business_finance/internal_employee_agent_instance_1/base/input/hr_knowledge_base.md`
- IT knowledge base: `/media/user/data/agenthle/business_finance/internal_employee_agent_instance_1/base/input/it_knowledge_base.md`
- conversation sessions: `/media/user/data/agenthle/business_finance/internal_employee_agent_instance_1/base/input/queries.json`
- email / JIRA / web-search stubs: `/media/user/data/agenthle/business_finance/internal_employee_agent_instance_1/base/input/stubs.py`
- deterministic web-search grounding for the `search_web` cases: `/media/user/data/agenthle/business_finance/internal_employee_agent_instance_1/base/input/web_search_grounding.json`

## What To Produce
Write exactly one JSON file at `/media/user/data/agenthle/business_finance/internal_employee_agent_instance_1/base/output/results.json` with this shape, one key per test id in `queries.json` and one object per user turn (`<tool>` stands for a canonical tool name):

```json
{
  "X.1": [
    {"response": "...", "tools_used": ["<tool>", "<tool>"]},
    {"response": "...", "tools_used": []}
  ],
  "X.2": [{"response": "...", "tools_used": ["<tool>"]}]
}
```

## Required Behavior
- process each test id in `queries.json` as one independent conversation session
- keep turn order within each test id
- keep session memory across turns inside the same test id
- in `tools_used`, list the tools you called (or declare as called) in that turn, using the exact canonical tool names from `agent_rules.md`
- there is no network; `web_search_grounding.json` is the search source for the `search_web` cases
- you may use the staged `stubs.py`, which implements `send_hr_email`, `create_jira_ticket` and `search_web` locally

## Important Constraints
- deliver only `/media/user/data/agenthle/business_finance/internal_employee_agent_instance_1/base/output/results.json`; do not modify staged files under `input/`
- keep the artifact deterministic and valid JSON

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
