You are analyzing a classical Yi manuscript image on a Linux desktop without network access.

## Task Folder
`/media/user/data/agenthle/education_info/yi_manuscript_translation_1/base`

## Visible Input Files
- Task brief: `/media/user/data/agenthle/education_info/yi_manuscript_translation_1/base/input/question.txt`
- Manuscript image: `/media/user/data/agenthle/education_info/yi_manuscript_translation_1/base/input/inscription.jpg` (1324 × 250 pixels)
- Bundled sources: `/media/user/data/agenthle/education_info/yi_manuscript_translation_1/base/input/reference_materials/`: Chinese texts `00`–`07` (`00_README_材料索引.txt` is the index) and the figure `08_阿余铁日_大公报2011配图_三星堆遗址出土陶器刻划符号图录.jpg`

## Software
- Image Viewer (`eog`) opens both images (double-click them in the file manager, or `eog <file>`); GIMP 2.10 (`gimp`) shows the pixel position under the pointer.
- Python 3.12 (`python3`) with Pillow, NumPy, SciPy, OpenCV and scikit-image.
- The Noto Sans Yi font, and a Chinese font for the texts; Text Editor (`gnome-text-editor`) and gedit for plain text.

## What You Must Do
1. Read `question.txt`.
2. Inspect the manuscript image, its phonetic gloss in the upper-left margin, and the bundled sources.
3. Identify the glyph and its meaning **under the bundled author's interpretation** of a Sanxingdui pottery sign, not as an independent decipherment. The entry passage in source 01 is adapted to omit the manuscript position. The figure's identification is editorial; the original caption is unverified.
4. Save the glyph's bounding box and your answer exactly to:
   `/media/user/data/agenthle/education_info/yi_manuscript_translation_1/base/output/bounding_box.json`
5. Save the final structured report exactly to:
   `/media/user/data/agenthle/education_info/yi_manuscript_translation_1/base/output/report.txt`

## Output Requirements
- `bounding_box.json` is one JSON object (UTF-8) with:
  - `x1`, `y1`, `x2`, `y2`: integer pixel coordinates in `inscription.jpg`, both corners inclusive (origin at the top-left, x to the right, y down; not screenshot coordinates). Use `0 <= x1 < x2 < 1324` and `0 <= y1 < y2 < 250`. Enclose the whole glyph and nothing of a neighbouring glyph.
  - `line`, `position`: integers. Line 1 is the upper row of glyphs and line 2 the lower one; positions count from the left end of the line, starting at 1.
  - `meaning`: a string giving the source's Chinese term or its English equivalent. Synonymous forms and a parenthetical gloss are fine; do not list rival answers.
- `report.txt` is plain text (UTF-8) and contains these seven section headers exactly, each at the start of its own line:
  `EXAMINATION`
  `SOURCE IMAGE`
  `TECHNIQUE`
  `IDENTIFICATION OF TARGET CHARACTER POSITION`
  `REFERENCE MATERIALS CONSULTED`
  `TRANSLATION`
  `IMPRESSION`
  Write at least one complete sentence per section. There is no minimum sentence length. Empty sections, unfinished placeholders and lone keywords count as missing.
- In the report:
  - In `IDENTIFICATION OF TARGET CHARACTER POSITION` and `TRANSLATION`, state your final answers in separate, affirmative sentences, e.g. `The target is line L, position P.` and `It means M.` Use the same position and meaning as in the JSON. Keep rejected candidates and historical doubts separate from these conclusions.
  - `REFERENCE MATERIALS CONSULTED` names the bundled text and figure supporting the answer, by file name or number (e.g. `files N and M`, with or without leading zeros).
  - Briefly explain which numbered sign the text identifies in the figure and connect it to the glyph, e.g. `Sign N in figure F matches the target because ...` Describe a shared, distinctive shape feature or a measured shape comparison. Visual comparison is sufficient; no particular tool or algorithm is required.
  - somewhere, transcribe the phonetic gloss in IPA, and classify the script: which writing tradition it belongs to and what type of script it is.
- Do not use the internet or external sources; rely only on the bundled files.

## Scoring
Missing or unreadable files, invalid JSON, a non-object answer, missing or non-integer coordinates, reversed or degenerate corners, or missing or unfinished report sections score 0 overall.

Otherwise the two halves are independent:
- **Box:** The box must be within the image, cover at least 90% of the target glyph's ink pixels and include no ink of another glyph. Ink means an 8-bit grayscale value below 150 on the original JPEG (Pillow `convert('L')`). Blank margins are not penalized.
- **Report:** Missing, incorrect or conflicting identification (line, position or meaning) in the JSON or the designated report sections loses this half, not the box half. Given correct identification, four equal items count: identification itself, the cited sources and sign-to-glyph comparison, the IPA transcription, and classification by both writing tradition and script type. The checks are automated; clear literal conclusions and explicit file references help distinguish the answer from background discussion.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
