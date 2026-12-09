# SSE Northbound Programmatic Trading Closed-Book Research

You are acting as a regulatory consultant. Use only the staged Shanghai Stock Exchange documents.

## Closed-Book Rule

- Use only the files staged under `input/`.
- Do not use external web search or outside regulatory knowledge.

## Client Inquiries

1. Multi-Broker Reporting: A Hong Kong investor has three Northbound accounts under one LEI. Do they need to report `杠杆资金规模` separately through each broker? Which fields of the reporting form, if any, may the investor fill in through one broker only, for all three accounts?
2. HFT Cost Calculation: For a high-frequency trading team with more than 20,000 daily orders, what are the specific numerical amounts for `流量费` and `撤单费` according to the provided rules? The team trades through one Northbound account, which submits more than 20,000 orders a day. Is that account's trading high-frequency trading under the provided rules, and what must the team report for it beyond the information every Northbound programmatic trader reports?
3. Software Naming: A French company uses home-grown software with no Chinese name; the software's original name is French: `Système de Négociation Rapide`. Can it report using only that original French name?

## Deliverable

Write exactly one JSON file to `output/research_answers.json`.

For each question, provide:

- `conclusion`: exactly `Yes`, `No`, or `Unknown`
- `citation_document`: exact Simplified Chinese document name
- `evidence_snippet`: exact Simplified Chinese excerpt copied from the staged materials
- `answer_text`: short English explanation

These four fields answer the first question of inquiries 1 and 2, and inquiry 3. The other questions of inquiries 1 and 2 take the structured answers that `output_contract.json` defines.
