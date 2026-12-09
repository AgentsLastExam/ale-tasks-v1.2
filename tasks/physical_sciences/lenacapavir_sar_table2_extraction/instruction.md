You are a medicinal chemistry researcher extracting one SAR table from a staged paper PDF on Linux. The machine has 4 CPUs, 15 GB of memory and 10 GB of disk, and no network.

## Your Task
Use the provided manuscript PDF to extract every compound in **Table 2** and reconstruct a full-molecule SMILES string for each row.

## Input Files
- Manuscript PDF: `/media/user/data/agenthle/physical_sciences/lenacapavir_sar_table2_extraction/table2/input/source_paper.pdf`

## Software
- PDF viewer `evince` and image viewer `eog` on the desktop; poppler's `pdftoppm`, `pdftotext`, `pdfinfo` and `pdfimages` on PATH
- Python 3.12 as `python` with RDKit (InChI included), PyMuPDF (`import pymupdf`, or the older `import fitz`), Pillow, NumPy, SciPy, pandas and Matplotlib

## What You Must Do
1. Open `/media/user/data/agenthle/physical_sciences/lenacapavir_sar_table2_extraction/table2/input/source_paper.pdf`
2. Go to Table 2, titled `SAR for R1 Analogs`
3. Use the scaffold shown above the table together with each row's R1 drawing
4. Reconstruct the full molecule for every compound row in Table 2
5. Save one CSV exactly to:
   `/media/user/data/agenthle/physical_sciences/lenacapavir_sar_table2_extraction/table2/output/submission.csv`

## Output Requirements
- The file must be a CSV
- The columns must be exactly, in this order:
  `Ligand_ID,SMILES,EC50_MT4`
- Include one row for every compound listed in Table 2
- `Ligand_ID` is the compound number printed in the table; a footnote letter after the number is ignored
- `SMILES` must describe the full molecule, not only the R1 fragment; any SMILES of the right molecule is accepted
- `EC50_MT4` is the MT4 EC50 in nM as reported in the table, compared as a number
- Only `output/submission.csv` is graded; scratch files may stay where you like

## Important Constraints
- Use the staged paper PDF as your source of truth

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
