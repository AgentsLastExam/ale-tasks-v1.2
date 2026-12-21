You are completing a psychology coding workbook on a Linux machine.

## Input Files
- Dataset workbook: `/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/input/ai_addiction_dataset_n95.xlsx`
- Codebook PDF: `/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/input/ai_addiction_codebook.pdf`

## Software
- Open the workbook with `/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/software/open_dataset.sh` (it opens a temporary copy in LibreOffice Calc)
- Open the codebook with `/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/software/open_codebook.sh`
- Or open both with `/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/software/open_inputs.sh`
- LibreOffice Calc (`libreoffice --calc`, `soffice`) and Python 3.12 (`python3`) with openpyxl, pandas, PyMuPDF, pypdf, pdfplumber, lxml and XlsxWriter are installed. The machine has 4 CPUs, 15 GB of memory and no network.

## What You Must Do
1. Read the codebook and use both title and body for each Reddit post. If text or an image is missing, code from the available evidence.
2. Complete F:AR on the first worksheet for all 95 posts (Excel rows 2–96). Keep the rows in place, A:E unchanged and the headers A1:AR1 in their original order. Header whitespace may be normalized. Extra columns after AR and additional sheets after the first are fine.
3. Choose exactly one focus in F:H. For G or H, skip the remaining sections: leave their codes false or blank. For F, apply the rules below.
4. Save the completed workbook exactly to `/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/output/ai_addiction_annotations_output.xlsx`.

## Rules
- Mark every applicable parent and subcode. A positive subcode requires its parent: J:T → I, V:Z → U, AB:AH → AA, AJ:AL → AI. A parent can be mentioned without a listed subcode.
- Choose the single best-fitting purpose: AN (Seeking Advice), AQ (Sharing Advice) or AR (Venting Frustration). If none fits, leave all three false. AO (whether addicted) and AP (how to quit) are optional subcodes **only under AN**; mark each kind of advice actually sought. AM is a section heading, not a fourth purpose; leave it blank or use it as a summary flag. It is not graded as a label.
- Use the codebook as the authority. Its examples illustrate the codes; look for the experience or purpose in context, including denials. Asking whether use counts as addiction is not itself a request for help quitting.
- J needs evidence of lost time or mental preoccupation, not duration alone. T needs concrete use time, not just “a long time.” For M look for compulsive use or failed efforts to limit it, not just a self-label or a wish to reduce use (S). For O look for harm to functioning, such as disrupted schoolwork or job duties. For AE look for enjoyment as a reason for use; do not infer a motive from the activity alone.
- Distinguish managing existing symptoms (Y) from onset attributed to use (Z). Assess each on its own evidence. Both require U, neither requires X.
- Use booleans, numeric 1/0 or the text 1/0, true/false, t/f, yes/no or y/n (case and surrounding spaces ignored). A blank means false. Constant formulas =TRUE(), =FALSE(), =TRUE, =FALSE, =1 and =0 need no cached result. For other formulas, recalculate and save with boolean results or paste values; the grader does not evaluate expressions.
- Do not modify files under `input/`.

## Assessment
The workbook must be readable and meet the layout, metadata, boolean and single-focus rules on **every row** to earn credit. Credit then reflects agreement with reviewed human annotations above a baseline of marking only F throughout. Unreliable reference rows, individual codes and some purpose blocks are excluded from agreement. Where more than one main purpose is supported, choose just one; in such blocks, AO/AP are compared only for a supported AN choice. Parent flags are checked for consistency, not matched to the reference. Inconsistent codes anywhere, including skipped sections, lose partial credit rather than invalidating the workbook.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
