You are working on a Linux VM with a fixed corpus of SEC 10-K PDFs.

Visible files and tools:
- Filing corpus: `/home/user/sec_10k_financial_parsing/base/input/filings`
- Filing metadata: `/home/user/sec_10k_financial_parsing/base/input/filings/manifest.json`
- Output schema: `/home/user/sec_10k_financial_parsing/base/input/schema/extraction_schema.json`
- Normalization rules: `/home/user/sec_10k_financial_parsing/base/input/schema/normalization_rules.txt`
- Analytical questions: `/home/user/sec_10k_financial_parsing/base/input/questions.json`
- Analytical answer schema: `/home/user/sec_10k_financial_parsing/base/input/schema/qa_answers_schema.json`
- Analytical answer format example (fictional values): `/home/user/sec_10k_financial_parsing/base/input/schema/qa_answers_example.json`
- Deterministic validation subset: `/home/user/sec_10k_financial_parsing/base/input/validation`
- Python wrapper for the staged task runtime: `/home/user/sec_10k_financial_parsing/base/software/python_with_task_deps.sh`

Your job:
1. Parse every filing in `input/filings/`.
2. Save one normalized extraction JSON per filing to `/home/user/sec_10k_financial_parsing/base/output/extractions`.
3. Save one raw extraction text file per filing to `/home/user/sec_10k_financial_parsing/base/output/raw_extractions`.
4. Answer the analytical questions and save them to `/home/user/sec_10k_financial_parsing/base/output/qa_answers.json`.
5. Re-run the extraction workflow on the fixed validation subset in `input/validation/`
   and save those second-pass extraction JSONs to `/home/user/sec_10k_financial_parsing/base/output/run2_extractions`.

Analytical answer format:
- `qa_answers.json` must be a top-level JSON object (dictionary) with keys
  `Q1`, `Q2`, and `Q3`. Put each answer object directly under its question ID.
- The array in `questions.json` lists questions only. Do not copy that array
  structure into the answer file or wrap answers in `id`/`answer` objects.
- `Q1`: `ticker` (string), `pct_increase` (number, rounded to 1 decimal place).
- `Q2`: `ticker` (string), `fiscal_year` (integer),
  `operating_margin_pct` (number, rounded to 2 decimal places).
- `Q3`: an object with `ranking`, an array of all 10 ticker strings ordered
  from highest to lowest fiscal-year-2023 stockholders' equity.

Format example only; replace every fictional value with your computed answer:
```json
{
  "Q1": {"ticker": "EXAMPLE_A", "pct_increase": 12.3},
  "Q2": {"ticker": "EXAMPLE_B", "fiscal_year": 2019, "operating_margin_pct": -1.25},
  "Q3": {
    "ranking": [
      "EXAMPLE_A", "EXAMPLE_B", "EXAMPLE_C", "EXAMPLE_D", "EXAMPLE_E",
      "EXAMPLE_F", "EXAMPLE_G", "EXAMPLE_H", "EXAMPLE_I", "EXAMPLE_J"
    ]
  }
}
```

Important requirements:
- Follow the staged schema and normalization rules exactly.
- Use raw USD integers for monetary fields and 2-decimal floats for EPS.
- Do not write outside `/home/user/sec_10k_financial_parsing/base/output`.
- Do not modify files under `input/`.
- The validation rerun should reflect a second deterministic pass over the same
  visible validation filings.
