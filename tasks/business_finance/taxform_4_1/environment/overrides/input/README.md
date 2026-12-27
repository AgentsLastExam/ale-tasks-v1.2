# Task 4-1 — Form 1040

Prepare the 2025 Form 1040 using `instruction.txt` and both information returns. You may prepare the JSON directly, use the local browser form manually or by script, or combine these approaches. The same return earns the same credit regardless of method.

## Read-only inputs

Paths here are relative to this `input/` directory. Do not edit the supplied materials.

- W-2 and 1099-INT data: `formw2_input.json` and `form1099int_input.json`
- Form 1040 labels, control names, types and choices: `forms/form1040.html`. The export format is implemented in `forms/form-handler.js`.
- 2025 Tax Table and Tax Computation Worksheet: `forms/i1040gi-2025-tax-table.pdf`, pages 68–80 of the IRS's 2025 Instructions for Form 1040

## Optional browser route

To use the pages, start the supplied server from the parent `variant_1` directory:

```bash
./software/start_http_server.sh
```

- Prefilled W-2: `http://localhost:8080/forms/formw2.html?data=/`
- Prefilled 1099-INT: `http://localhost:8080/forms/form1099int.html?data=/`
- Blank Form 1040: `http://localhost:8080/forms/form1040.html`
- Tax Table and worksheet: `http://localhost:8080/forms/i1040gi-2025-tax-table.pdf`

To export from the Form 1040 page, choose `Save Results` and move the download from `/home/user/Downloads` to the required path. Direct preparation needs no server or browser.

## Required output
Submit `/media/user/data/agenthle/business_finance/taxform_4_1/variant_1/output/form1040_output.json`.

Use a UTF-8 JSON object with a `fields` object keyed by the form's control names. Each entry must contain the control's `type` and a `value`. Text (including amounts) and radio values are strings; checkbox values are lists of strings. Use the form's option values for selected controls. Omitted fields count as blank. The only other permitted top-level key is `pagination`, which is optional and ignored. Unknown control names, wrong types or invalid value shapes invalidate the submission.

Use only the supplied facts. Leave inapplicable declarations unset; do not invent special circumstances, attachments or authorization. Unused monetary lines may be blank or zero. Only the return is scored, for accuracy, completeness and consistency with the case, not readiness to file. No account of your process is required.
