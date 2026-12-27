You are a medicinal chemistry researcher extracting a structure-activity table on Linux. The machine has 4 CPUs, 15 GB of memory and 10 GB of disk, and no network.

## Your Task
Use the uploaded paper PDF to reconstruct the nine compounds in **Table 1** and produce a CSV with validated SMILES strings.

## Input Files
- Paper PDF: `/media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction/table1/input/source_paper.pdf`

## Software
- Ketcher 3.18.0, an optional structure editor, is available locally at
  `http://127.0.0.1:8089/index.html`; open it in Firefox with
  `/media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction/table1/software/open_checker.sh`
- PDF viewer `evince` and image viewer `eog` on the desktop; poppler's `pdftoppm`, `pdftotext`, `pdfinfo` and `pdfimages`, and `xclip` for the clipboard, on PATH
- Python 3.12 as `python` with RDKit (InChI included), PyMuPDF (`import pymupdf`, or the older `import fitz`), Pillow, NumPy, SciPy, pandas and Matplotlib

## What You Must Do
1. Open `/media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction/table1/input/source_paper.pdf`
2. Locate Table 1 in the paper titled:
   `Discovery of EGT710, an Oral Nonpeptidomimetic Reversible Covalent SARS-CoV-2 Main Protease Inhibitor`
3. Extract compounds `1` through `9`
4. Reconstruct each compound and validate that its SMILES string parses and represents the structure shown for that ID in Table 1. Use Ketcher, RDKit, or an equivalent offline method.
5. Save a CSV exactly to:
   `/media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction/table1/output/submission.csv`

## Output Requirements
- Use a comma-separated CSV in UTF-8, or UTF-16 or UTF-32 with a byte-order mark.
- The columns must be exactly, in this order:
  `Compound_ID,SMILES,IC50_uM,Solubility_mM`
- Each nonempty record must contain four fields, with no extra delimiters or unlabelled fields. Quote fields containing commas. Entirely empty records are ignored.
- Include exactly one row each for compound IDs `1,2,3,4,5,6,7,8,9`
- Report the assay values in the units named in the headers. Omit unit suffixes and replicate counts. For a bound, keep the inequality exactly as printed before the number.
- Only `output/submission.csv` is graded; scratch files may stay where you like

## Evaluation
- An incorrect header, a nonempty record with the wrong number of fields, or a blank or duplicate `Compound_ID` makes the file unscorable and earns zero.
- Otherwise, the score is the fraction of the nine requested IDs for which the chemical identity and both assay values match Table 1. Equivalent SMILES spellings and numerically equivalent values with the same comparator count as matches.
- Grading checks the submitted data, not how you validated them. No separate validation record is graded.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
