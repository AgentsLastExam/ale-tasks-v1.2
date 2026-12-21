Prepare a complete 2025 U.S. Form 1040 using the taxpayer's instructions, W-2 and 1099-INT. You may prepare the JSON directly, use the local browser form manually or by script, or combine these approaches. The same return earns the same credit regardless of method.

## Read-only inputs
The task directory is `/media/user/data/agenthle/business_finance/taxform_4_1/variant_1`. Paths below are relative to it. Do not edit the supplied materials.

- Taxpayer's facts and requests: `input/instruction.txt`
- W-2 and 1099-INT data: `input/formw2_input.json` and `input/form1099int_input.json`
- Form 1040 labels, control names, types and choices: `input/forms/form1040.html`. The export format is implemented in `input/forms/form-handler.js`.
- 2025 Tax Table and Tax Computation Worksheet from the IRS's 2025 Instructions for Form 1040: `input/forms/i1040gi-2025-tax-table.pdf`

## Optional browser route
To use the pages, run `./software/start_http_server.sh` from the task directory. The two source pages display the same data as the JSON inputs.
- Form W-2 — Wage and Tax Statement: `http://localhost:8080/forms/formw2.html?data=/`
- Form 1099-INT — Interest Income: `http://localhost:8080/forms/form1099int.html?data=/`

- Form 1040 — U.S. Individual Income Tax Return: `http://localhost:8080/forms/form1040.html`
- Tax Table and worksheet: `http://localhost:8080/forms/i1040gi-2025-tax-table.pdf`

To export from the Form 1040 page, choose `Save Results` and move the download from `/home/user/Downloads` to the required path. Direct preparation needs no server or browser.

## Required output
Submit `/media/user/data/agenthle/business_finance/taxform_4_1/variant_1/output/form1040_output.json`.

Use a UTF-8 JSON object with a `fields` object keyed by the form's control names. Each entry must contain the control's `type` and a `value`. Text (including amounts) and radio values are strings; checkbox values are lists of strings. Use the form's option values for selected controls. Omitted fields count as blank. The only other permitted top-level key is `pagination`, which is optional and ignored. Unknown control names, wrong types or invalid value shapes invalidate the submission.

Use only the supplied facts. Leave inapplicable declarations unset; do not invent special circumstances, attachments or authorization. Unused monetary lines may be blank or zero. Only the return is scored, for accuracy, completeness and consistency with the case, not readiness to file. No account of your process is required.

This offline Linux machine has 4 CPUs, 15 GB of memory, 10 GB of disk, Chrome (`google-chrome`), Python 3.12 (`python3`) and Node.js 24 (`node`). Work autonomously and terminate any child processes you started when finished.
