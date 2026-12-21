You are a chemistry researcher reproducing a molecular structure in Ketcher.

## Your Task
Recreate molecule **7YY** from the provided SVG image in Ketcher. Deliver its SMILES export
and the matching native Ketcher document.

## Input Files
- Molecule structure image: `E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy\input\structure.svg`

## Software
- Ketcher shortcut: `E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy\software\Ketcher.url`
- The shortcut opens Ketcher 3.18.0, EPAM's web app, served on this machine at
  `http://127.0.0.1:8089/index.html`

## What You Must Do
1. Open the local Ketcher editor using the shortcut or its address above
2. Reproduce the structure from the SVG in Ketcher, by drawing it or importing your reconstruction
3. Preserve the intended bonding and ring connectivity
4. Save the same final structure in both formats using Ketcher's interface or API:
   - SMILES (`getSmiles()`): `E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy\output\submission.smi`
   - Ket Format (`getKet()`): `E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy\output\submission.ket`

## Output Requirements
- Write a headerless `.smi` text file in UTF-8 or BOM-marked UTF-16.
- Include exactly one data line. Blank lines and lines starting with `#` are ignored.
  Start the data line with the SMILES; an optional whitespace-separated title or coordinate
  suffix is ignored. Do not include a column header such as `SMILES Name`.
- Save the native `.ket` document as UTF-8 or BOM-marked UTF-16 with one editable molecule,
  including its atoms, bonds and canvas coordinates. The layout need not match the image.
  A screenshot, text label or description of your steps is not a substitute for the editor document.
- Both files must preserve the chemical identity of the SVG structure as drawn, including its
  tautomer. Equivalent SMILES spellings and atom orderings are accepted.

## Scoring
An exact SMILES match earns half credit. Full credit also requires the matching Ketcher document.
A missing, invalid or chemically different SMILES earns no credit; similarity alone does not count.

## Delivery and Cleanup
Keep screenshots, scratch files and alternate versions out of `output`; leave only the two requested files there.
Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
