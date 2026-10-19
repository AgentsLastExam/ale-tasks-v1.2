You are preparing a U.S. tax return inside a browser-based local task environment.

## Variant
`variant_1`: W-2 income with a single Form 1040 output.

## Runtime Entry Points
- Start the local HTTP server by running: `C:\Users\User\taxform_4_1\variant_1\software\start_http_server.bat`
- Read the taxpayer instructions at: `C:\Users\User\taxform_4_1\variant_1\input\instruction.txt`

## Source Forms To Read
These pages are prefilled reference documents. Read them, but do not edit them.
- Form W-2 — Wage and Tax Statement: `http://localhost:8080/forms/formw2.html?data=/`

## Output Forms To Complete
Fill these blank return pages in the browser, then click `Save Results` on each one.
- Form 1040 — U.S. Individual Income Tax Return: `http://localhost:8080/forms/form1040.html`

## What You Must Do
1. Run `C:\Users\User\taxform_4_1\variant_1\software\start_http_server.bat` to serve the staged `input/` directory on `http://localhost:8080`.
2. Read `C:\Users\User\taxform_4_1\variant_1\input\instruction.txt` carefully.
3. Open every source form listed above and extract the needed values.
4. Open every output form listed above and complete the tax return.
5. Click `Save Results` on each required output form.
6. Move the downloaded JSON file(s) into `C:\Users\User\taxform_4_1\variant_1\output`.

## Required Final Output Files
Place these exact files in `C:\Users\User\taxform_4_1\variant_1\output`:
- `form1040_output.json`
