You are working on a Linux VM to perform a compliance audit of GPT Actions
against OpenAI's published GPT Actions Usage Policy. All inputs are staged
locally on this VM. No network access is required or permitted.

## Input Files (read-only)
- Pre-classified Action data: `/home/user/llm_ecosystem_privacy_audit_realdata_1/base/input/pp_action_data_entities.json`
- Data taxonomy (CSV, UTF-8 BOM): `/home/user/llm_ecosystem_privacy_audit_realdata_1/base/input/taxonomy.csv`
- OpenAI GPT Actions Usage Policy + Policy-to-Taxonomy Mapping Guide: `/home/user/llm_ecosystem_privacy_audit_realdata_1/base/input/openai_gpt_actions_usage_policy.md`
- GPT → Action metadata: `/home/user/llm_ecosystem_privacy_audit_realdata_1/base/input/gpt_action_metadata.json`

## Your Task
1. Parse all four input files using only Python 3 standard library modules
   (`json`, `csv`, `re`, `collections`).
   - If you want to script the audit, use the canonical task-local Python
     entry point `/home/user/llm_ecosystem_privacy_audit_realdata_1/base/software/python`. It `exec`s the preinstalled system
     interpreter at `/usr/bin/python`.
2. Apply the Policy-to-Taxonomy Mapping Guide inside the policy markdown
   verbatim — it is the authoritative mapping from taxonomy `data_type`
   values to CRITICAL and HIGH violations.
3. Produce `/home/user/llm_ecosystem_privacy_audit_realdata_1/base/output/policy_violations.json` as a JSON document with:
   - `total_violations`: integer
   - `severity_breakdown`: object with `CRITICAL` and `HIGH` counts
   - `violations`: list, one entry per offending Action field. Each entry
     must include `severity` (CRITICAL or HIGH), `policy_clause` (the
     specific clause from the policy markdown), `action_domain` (the
     backend domain, i.e. the left-hand side of the `"<domain>, <api_name>"`
     key in `pp_action_data_entities.json`), `api_name`, `data_field_name`,
     and `data_type`. Entries missing `policy_clause` or `action_domain`
     will be discarded before scoring.
4. Produce `/home/user/llm_ecosystem_privacy_audit_realdata_1/base/output/cross_domain_exposure_report.csv` with this exact header row:
   `domain,gpt_count,action_count,avg_datatypes_per_action,union_datatypes_count,amplification_factor,union_datatypes`
   Include exactly one row for every backend `domain` that is served by at
   least 3 distinct GPTs (measured from `gpt_action_metadata.json`).
   - `action_count` is the number of Actions on that backend domain that
     appear in `pp_action_data_entities.json`.
   - `avg_datatypes_per_action` is the mean number of distinct `data_type`
     values collected per Action on that domain.
   - `union_datatypes_count` is the number of distinct `data_type` values
     aggregated across all Actions on that domain.
   - `amplification_factor` is the string
     `f"{round(union_datatypes_count / avg_datatypes_per_action, 3)}x"`
     (note the trailing `x` suffix; three-decimal numeric prefix).
   - `union_datatypes` is a semicolon-delimited, alphabetically sorted list
     of the distinct `data_type` values.

## Hints
- `taxonomy.csv` begins with a UTF-8 BOM — open it with `encoding="utf-8-sig"`.
- Keys in `pp_action_data_entities.json` are literal `"<domain>, <api_name>"`
  strings separated by `", "` (comma + single space). Split on the first
  `", "` only; some `api_name` values contain commas.
- Do not modify any file under `/home/user/llm_ecosystem_privacy_audit_realdata_1/base/input`.
- Write only to `/home/user/llm_ecosystem_privacy_audit_realdata_1/base/output`.
