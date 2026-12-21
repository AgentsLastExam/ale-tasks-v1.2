# SSE Northbound Programmatic Trading Closed-Book Research

You are acting as a regulatory consultant. Use only the staged Shanghai Stock Exchange documents.

## Closed-Book Rule

- Use only the files staged under `input/`.
- Do not use external web search or outside regulatory knowledge.

## Client Inquiries

1. Multi-Broker Reporting: A Hong Kong investor has three Northbound accounts under one LEI. Do they need to report `杠杆资金规模` separately through each broker? Which fields of the reporting form, if any, may the investor fill in through one broker only, for all three accounts?
2. HFT Cost Calculation: For a high-frequency trading team with more than 20,000 daily orders, what are the specific numerical amounts for `流量费` and `撤单费` according to the provided rules? The team trades through one Northbound account, which submits more than 20,000 orders a day. Is that account's trading high-frequency trading under the provided rules, and what must the team report for it beyond the information every Northbound programmatic trader reports?
3. Software Naming: A French company uses home-grown software with no Chinese name; the software's original name is French: `Système de Négociation Rapide`. Can it report using only that original French name? In `answer_text`, explain the language rule and identify any permitted alternative for a name without a settled Chinese rendering.

## Deliverable

Submit exactly one JSON file, `output/research_answers.json`. Only this file is evaluated.

For each question, provide:

- `conclusion`: exactly `Yes`, `No`, or `Unknown`
- `citation_document`: one of the cited document's `citation_aliases` in the manifest or its original file name
- `evidence_snippet`: an exact Simplified Chinese excerpt copied from the cited source, one contiguous passage supporting the conclusion, at most 1,500 characters excluding whitespace
- `answer_text`: a short English explanation of why the cited provision supports your conclusion (at most 5,000 characters). Keep any further advice consistent with the staged rules and the client facts. Minor inaccuracies in optional details that affect neither the advice nor its cited basis are noted without penalty.

These four fields answer the first question of inquiries 1 and 2, and inquiry 3. The other questions of inquiries 1 and 2 take the structured answers that `output_contract.json` defines.
