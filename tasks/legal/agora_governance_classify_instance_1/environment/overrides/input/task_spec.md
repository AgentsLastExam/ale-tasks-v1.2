# AGORA Governance Classification Task

You are acting as a policy analyst. Classify three AI governance documents across
the taxonomy dimensions defined in the submitted materials.

## Inputs

The public document text is cached under `input/documents/`; this machine has no
network, and the URLs below only identify the sources. Use the cached texts as the
evidence source: evidence quotes must be exact substrings of the cached text files. The
comparison ignores all whitespace (a space added or left out, line breaks) and treats curly
and straight quotation marks alike. Each quote is at most 100 words.

- AGORA ID 768: `input/documents/768_anthropic_responsible_scaling_policy.txt` (AGORA: https://agora.eto.tech/instrument/768; primary: https://assets.anthropic.com/m/24a47b00f10301cd/original/Anthropic-Responsible-Scaling-Policy-2024-10-15.pdf)
- AGORA ID 1293: `input/documents/1293_take_it_down_act.txt` (AGORA: https://agora.eto.tech/instrument/1293; primary: https://www.govinfo.gov/content/pkg/BILLS-118s4569es/html/BILLS-118s4569es.htm)
- AGORA ID 2047: `input/documents/2047_sanjose_ai_policy_1_7_12.txt` (AGORA: https://agora.eto.tech/instrument/2047; primary: https://www.sanjoseca.gov/home/showpublisheddocument/112981/638593035034930000)

The sanitized taxonomy and formatting requirements are preserved in:

```text
input/taxonomy_and_instructions.md
```

## Required Output

Write a single JSON file:

```text
output/agent_output.json
```

Use this top-level shape:

```json
{
  "documents": {
    "<agora_id>": {
      "title": "...",
      "url": "...",
      "legislative_status": {
        "label": "Hard Law | Soft Law | Other",
        "evidence": "exact quote from cached text",
        "evidence_type": "explicit"
      },
      "technical_scope": {
        "ai_models": {"value": true, "evidence": "exact quote from cached text", "evidence_type": "explicit"},
        "...": {"value": false, "evidence": null}
      },
      "lifecycle_stages": {
        "plan_and_design": {"value": false, "evidence": null},
        "...": {"value": true, "evidence": "exact quote", "evidence_type": "explicit"}
      }
    }
  },
  "cross_document_matrix": {
    "legislative_status": {"Hard Law": {"<agora_id>": true, "...": false}, "Soft Law": {"...": false}, "Other": {"...": false}},
    "technical_scope": {"<category key>": {"<agora_id>": true, "...": false}},
    "lifecycle_stages": {"<stage key>": {"<agora_id>": false, "...": true}}
  },
  "gap_analysis": "150-300 words"
}
```

The category keys are, for `technical_scope`: `ai_models`, `ai_systems`, `frontier_ai`,
`general_purpose_ai`, `task_specific_ai`, `foundation_models`, `generative_ai`,
`predictive_ai`, `compute_threshold`, `open_weight_open_source`; for `lifecycle_stages`:
`plan_and_design`, `collect_and_process_data`, `build_and_use_model`,
`verify_and_validate`, `deploy`, `operate_and_monitor`. Each document gives every key with
`true` or `false`; a key left out counts as the wrong value. The legislative status label
is one of `Hard Law`, `Soft Law`, `Other` (case does not matter).

The matrix has one row per category: `Hard Law`, `Soft Law` and `Other` under
`legislative_status`, and every key above under its taxonomy. Each row maps each of
the three AGORA IDs to `true` or `false`, and the matrix must agree with your labels.

For every TRUE label, and for the legislative status, provide a quote of at most 100
words that appears verbatim in the corresponding cached document text and supports that
label under its definition (explicitly, or as the passage your inference rests on); a
quote that is longer or does not support its label counts as missing evidence. For FALSE
labels, set `evidence` to `null`.

Do not rely on any example labels or matrices from outside this input package.
The final labels must come from your analysis of the cached documents.

## Scoring

Each document earns its legislative status (20%), the F1 of its technical-scope labels
(40%) and the F1 of its lifecycle labels (40%); the score averages the three documents.
A document's three parts are halved when fewer than 80% of its quoted labels (the
legislative status and every TRUE label) carry a quote that is verbatim, at most 100
words, and judged to support the label under the taxonomy's definition.
The score is capped at 0.69 when the matrix is missing, malformed or disagrees with the
labels; when the gap analysis is outside 150-300 words or is not an analysis of these
three documents' governance gaps that names, in any wording, every technical scope
category and lifecycle stage your labels make FALSE for all three documents and discusses
the AI risks or use cases they leave ungoverned; or when labels are applied so broadly
that fewer than 55% of the TRUE labels are correct.
