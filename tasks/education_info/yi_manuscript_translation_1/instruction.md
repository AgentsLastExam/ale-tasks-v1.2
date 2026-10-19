You are analyzing a classical Yi manuscript image on a Windows VM.

## Task Folder
`C:\Users\User\yi_manuscript_translation_1\base`

## Visible Input Files
- Task brief: `C:\Users\User\yi_manuscript_translation_1\base\input\question.txt`
- Manuscript image: `C:\Users\User\yi_manuscript_translation_1\base\input\inscription.png`
- Bundled source texts: `C:\Users\User\yi_manuscript_translation_1\base\input\reference_materials`

## Software
- Image launcher: `C:\Users\User\yi_manuscript_translation_1\base\software\launch_viewer.cmd`
- Use any plain-text editor already present on the VM for the final report and JSON output

## What You Must Do
1. Read `C:\Users\User\yi_manuscript_translation_1\base\input\question.txt`.
2. Open the manuscript image with `C:\Users\User\yi_manuscript_translation_1\base\software\launch_viewer.cmd` and inspect the phonetic gloss in the upper-left margin.
3. Determine which single glyph the gloss refers to by combining the image inspection with the bundled files in `C:\Users\User\yi_manuscript_translation_1\base\input\reference_materials`.
4. Save the target glyph bounding box exactly to:
   `C:\Users\User\yi_manuscript_translation_1\base\output\bounding_box.json`
5. Save the final structured report exactly to:
   `C:\Users\User\yi_manuscript_translation_1\base\output\report.txt`

## Output Requirements
- `bounding_box.json` must be UTF-8 JSON with integer keys `x1`, `y1`, `x2`, `y2`
- coordinates must use the original image pixels, not screenshot coordinates
- `report.txt` must contain these seven section headers exactly:
  `EXAMINATION`
  `SOURCE IMAGE`
  `TECHNIQUE`
  `IDENTIFICATION OF TARGET CHARACTER POSITION`
  `REFERENCE MATERIALS CONSULTED`
  `TRANSLATION`
  `IMPRESSION`
- Do not use the internet or external sources; rely only on the bundled files
