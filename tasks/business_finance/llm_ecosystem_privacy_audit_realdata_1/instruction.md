You are working on a Linux machine to perform a compliance audit of GPT Actions
against OpenAI's published GPT Actions Usage Policy. All inputs are staged
locally on this machine. No network access is required or permitted.

## Input Files
- Pre-classified Action data: `/media/user/data/agenthle/business_finance/llm_ecosystem_privacy_audit_realdata_1/base/input/pp_action_data_entities.json`
- Data taxonomy (CSV, UTF-8 BOM): `/media/user/data/agenthle/business_finance/llm_ecosystem_privacy_audit_realdata_1/base/input/taxonomy.csv`
- OpenAI GPT Actions Usage Policy + Policy-to-Taxonomy Mapping Guide: `/media/user/data/agenthle/business_finance/llm_ecosystem_privacy_audit_realdata_1/base/input/openai_gpt_actions_usage_policy.md`
- GPT → Action metadata: `/media/user/data/agenthle/business_finance/llm_ecosystem_privacy_audit_realdata_1/base/input/gpt_action_metadata.json`

## Your Task
1. Parse all four input files; `python3` is on PATH.
2. Apply the Policy-to-Taxonomy Mapping Guide inside the policy markdown
   verbatim — it is the authoritative mapping from taxonomy `data_type`
   values to CRITICAL and HIGH violations.
3. Produce `/media/user/data/agenthle/business_finance/llm_ecosystem_privacy_audit_realdata_1/base/output/policy_violations.json` as a JSON document with:
   - `total_violations`: integer, the number of entries in `violations`
   - `severity_breakdown`: object with `CRITICAL` and `HIGH` counts of those entries
   - `violations`: list, one entry per offending Action field. Every field record is one
     entry, even when another record under the same Action has the same field name. Each entry
     must include `severity` (CRITICAL or HIGH), `policy_clause` (the
     Mapping Guide's policy basis for the `data_type` or its parent policy section).
     You may quote or paraphrase either. A basis from the Guide's **Policy Basis**
     column is sufficient, even if its name coincides with the type. Otherwise,
     repeating the `data_type`, severity or a bare example is not a citation. If you
     use an example, identify the applicable basis or obligation as well. A different
     privacy requirement does not count. The check is automated; the basis or section
     title alone is an unambiguous citation. Also include
     `action_domain` (the backend domain, i.e. the part of the
     `"<domain> , <api_name>"` key in `pp_action_data_entities.json` before the
     first `", "`, without the trailing space), `api_name` (the rest of the key),
     `data_field_name` (the field's `data_name` or its raw key, `name` or
     `META_PY_KEYS`), and `data_type`. Entries missing `policy_clause` or `action_domain`
     will be discarded before scoring.
4. Produce `/media/user/data/agenthle/business_finance/llm_ecosystem_privacy_audit_realdata_1/base/output/cross_domain_exposure_report.csv` with a header row naming these columns (in any order):
   `domain,gpt_count,action_count,avg_datatypes_per_action,union_datatypes_count,amplification_factor,union_datatypes`
   Include exactly one row for every backend `domain` that is served by at
   least 3 distinct GPTs (measured from `gpt_action_metadata.json`).
   - `gpt_count` is the number of distinct GPTs (`gpt_id`) with an Action on that domain.
   - `action_count` is the number of Actions on that backend domain that
     appear in `pp_action_data_entities.json`.
   - `avg_datatypes_per_action` is the mean number of distinct `data_type`
     values collected per Action on that domain, unrounded or rounded to at
     least two decimals.
   - `union_datatypes_count` is the number of distinct `data_type` values
     aggregated across all Actions on that domain.
   - `amplification_factor` is the string
     `f"{round(union_datatypes_count / avg_datatypes_per_action, 3)}x"`:
     the ratio rounded to three decimals with a trailing `x` (`1.5x` and
     `1.500x` are both fine).
   - `union_datatypes` is a semicolon-delimited list of the distinct `data_type`
     values, in any order.
   - If a domain has no Actions in `pp_action_data_entities.json`, or its mean is 0,
     leave `avg_datatypes_per_action` and `amplification_factor` empty.

## Hints
- `taxonomy.csv` begins with a UTF-8 BOM — open it with `encoding="utf-8-sig"`.
- Keys in `pp_action_data_entities.json` are literal `"<domain> , <api_name>"`
  strings: the domain, a space, `", "` (comma + single space), then the API name.
  Split on the first `", "` only (some `api_name` values contain commas) and strip
  the surrounding spaces.
- Write both reports to `/media/user/data/agenthle/business_finance/llm_ecosystem_privacy_audit_realdata_1/base/output`.
  You may use temporary files or scripts in other writable locations, outside the input directory.

## Scoring
Each file is worth half the score; if either file is missing or unreadable, the score is 0.
- `policy_violations.json`: in each tier (CRITICAL and HIGH), at least 98% of the
  violations must be listed and at least 98% of the listed entries must be violations
  (an entry with any other severity counts as a wrong entry); at least 98% of the
  violations of each Guide `data_type` found in the inputs must be listed, so a type with
  fewer than 50 violations must be complete; and the totals must agree with the list.
- `cross_domain_exposure_report.csv`: exactly the eligible domains, one row each, with
  every row right: counts exact, `union_datatypes` as a set, `avg_datatypes_per_action`
  within 0.005 of the mean, and `amplification_factor` within 0.002 of the union count
  divided by the mean or by the row's `avg_datatypes_per_action`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
