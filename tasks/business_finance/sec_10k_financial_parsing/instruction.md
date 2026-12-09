You are working in a Linux environment with a fixed corpus of SEC 10-K PDFs. The machine has 4 CPUs, 31 GB of memory and 20 GB of disk, and no network access.

Visible files and tools:
- Filing corpus: `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/input/filings`
- Filing metadata: `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/input/filings/manifest.json`
- Exhibit 13 of eight filings: `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/input/filings/<stem>_EX13.pdf`
- Output schema: `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/input/schema/extraction_schema.json`
- Normalization rules and field definitions: `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/input/schema/normalization_rules.txt`
- Analytical questions: `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/input/questions.json`
- Analytical answer schema: `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/input/schema/qa_answers_schema.json`
- Analytical answer format example (fictional values): `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/input/schema/qa_answers_example.json`
- Deterministic validation subset: `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/input/validation`
- Python wrapper for the staged task runtime: `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/software/python_with_task_deps.sh` (the runtime, with pdfplumber, pypdf, pydantic and jsonschema, is the system `python`)

Your job:
1. Parse every filing in `input/filings/`: the 100 10-K PDFs listed in `manifest.json`.
2. Save one normalized extraction JSON per filing to `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/output/extractions`, named after the PDF: `<stem>.json`, where `<stem>` is the PDF's file name without `.pdf` (for example `AAPL_10K_2015.json`).
3. Save one raw extraction text file per filing to `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/output/raw_extractions`, named `<stem>.txt`: the full extracted text of that 10-K PDF, in page order. For a filing with an Exhibit 13 you may append the exhibit's text after it.
4. Answer the analytical questions and save them to `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/output/qa_answers.json`.
5. Re-run the extraction workflow on the fixed validation subset in `input/validation/`
   and save those second-pass extraction JSONs to `/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/output/run2_extractions`, named `<stem>.json` as in step 2.

Exhibit 13: eight 10-Ks, Walmart's for fiscal years 2015–2017 (`WMT_10K_2015` to `WMT_10K_2017`) and Pfizer's for fiscal years 2015–2019 (`PFE_10K_2015` to `PFE_10K_2019`), incorporate their financial statements by reference to Exhibit 13 of the same filing (Walmart's annual report to shareholders, Pfizer's Financial Report). That exhibit, as filed with the 10-K, is supplied beside it as `<stem>_EX13.pdf`, for example `input/filings/PFE_10K_2015_EX13.pdf`. It is part of that filing, not a filing of its own: read those filings' financial values from it.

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
- Follow the staged schema and normalization rules exactly. `normalization_rules.txt` defines which statement line each financial field takes.
- Use raw USD integers for monetary fields and 2-decimal floats for EPS.
- The validation rerun should reflect a second deterministic pass over the same
  visible validation filings.
- Besides each field on its own, each filing's balance sheet is checked as a whole: it counts only when `total_assets`, `total_liabilities` and `stockholders_equity` all match the filing.
- A filing whose raw extraction text is missing or nearly empty earns no credit for its extraction JSON or its rerun.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
