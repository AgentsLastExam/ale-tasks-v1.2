You are preparing a U.S. tax return inside a browser-based local task environment on Linux. The machine has 4 CPUs, 15 GB of memory and 10 GB of disk, and no network. The browser is Google Chrome (`google-chrome`, also on the dock), which saves downloads to `/home/user/Downloads`; Python 3.12 (`python3`) and Node.js 24 (`node`) are installed.

## Variant
`variant_1`: W-2 and 1099-INT source forms with a single Form 1040 output.

## Runtime Entry Points
- Start the local HTTP server by running: `/media/user/data/agenthle/business_finance/taxform_4_1/variant_1/software/start_http_server.sh`
- Read the taxpayer instructions at: `/media/user/data/agenthle/business_finance/taxform_4_1/variant_1/input/instruction.txt`

## Source Forms To Read
These pages are prefilled reference documents. Read them, but do not edit them.
- Form W-2 — Wage and Tax Statement: `http://localhost:8080/forms/formw2.html?data=/`
- Form 1099-INT — Interest Income: `http://localhost:8080/forms/form1099int.html?data=/`

## Reference Material
- 2025 Tax Table and Tax Computation Worksheet, from the IRS's 2025 Instructions for Form 1040: `/media/user/data/agenthle/business_finance/taxform_4_1/variant_1/input/forms/i1040gi-2025-tax-table.pdf` (also at `http://localhost:8080/forms/i1040gi-2025-tax-table.pdf`)

## Output Forms To Complete
Fill these blank return pages in the browser, then click `Save Results` on each one.
- Form 1040 — U.S. Individual Income Tax Return: `http://localhost:8080/forms/form1040.html`

## What You Must Do
1. Run `/media/user/data/agenthle/business_finance/taxform_4_1/variant_1/software/start_http_server.sh` to serve the staged `input/` directory on `http://localhost:8080`.
2. Read `/media/user/data/agenthle/business_finance/taxform_4_1/variant_1/input/instruction.txt` carefully.
3. Open every source form listed above and extract the needed values.
4. Open every output form listed above and complete the tax return.
5. Click `Save Results` on each required output form.
6. Move the downloaded JSON file(s) into `/media/user/data/agenthle/business_finance/taxform_4_1/variant_1/output`.

## Required Final Output Files
Place these exact files in `/media/user/data/agenthle/business_finance/taxform_4_1/variant_1/output`:
- `form1040_output.json`

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
