# Task 4-1 — Setup Instructions

## Prerequisites

Serve the `input/` directory as a static file server on port 8080:

```bash
cd input/
python3 -m http.server 8080
```

## Task Instruction

Read `instruction.txt` for the detailed task description, including taxpayer information, income details, and filing instructions.

## Pages to Open

Open the following pages in a browser, in this order:

1. **Form W-2 — Wage and Tax Statement**
   ```
   http://localhost:8080/forms/formw2.html?data=/
   ```
2. **Form 1099-INT — Interest Income**
   ```
   http://localhost:8080/forms/form1099int.html?data=/
   ```
3. **Form 1040 — U.S. Individual Income Tax Return**
   ```
   http://localhost:8080/forms/form1040.html
   ```

## Source Forms (Read-Only Reference)

These forms are pre-filled with data. The agent should **read** values from them but not modify them:

- **Form W-2 — Wage and Tax Statement** — data loaded from `formw2_input.json`
- **Form 1099-INT — Interest Income** — data loaded from `form1099int_input.json`

## Reference Material

- **2025 Tax Table and Tax Computation Worksheet** — `forms/i1040gi-2025-tax-table.pdf`, pages 68–80 of the IRS's 2025 Instructions for Form 1040

## Output Forms (To Fill / Correct)

These are the forms the agent must fill in or correct. After completing, click **Save Results** on each form to download the output JSON.

- **Form 1040 — U.S. Individual Income Tax Return** — starts blank

## Expected Output Files

After the agent saves each form, collect the downloaded JSON files. The expected output files are:

- `form1040_output.json`

## Handling Saved Files

After you click **Save Results**, keep the downloaded JSON files and place them in the benchmark output directory requested by the task instructions.
