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
3. Identify the glyph of the manuscript that the bundled sources tie to a Sanxingdui pottery sign, and determine its meaning from the bundled sources.
4. Save the glyph's bounding box and your answer exactly to:
   `/media/user/data/agenthle/education_info/yi_manuscript_translation_1/base/output/bounding_box.json`
5. Save the final structured report exactly to:
   `/media/user/data/agenthle/education_info/yi_manuscript_translation_1/base/output/report.txt`

## Output Requirements
- `bounding_box.json` is one JSON object (UTF-8) with:
  - `x1`, `y1`, `x2`, `y2`: integers, the glyph's bounding box in the pixels of `inscription.jpg` (origin at the top-left, x to the right, y down; not screenshot coordinates). Enclose the whole glyph and nothing of a neighbouring glyph.
  - `line`, `position`: integers. Line 1 is the upper row of glyphs and line 2 the lower one; positions count from the left end of the line, starting at 1.
  - `meaning`: the glyph's basic meaning, as the Chinese character the sources give for it.
- `report.txt` is plain text (UTF-8) and contains these seven section headers exactly, each at the start of its own line:
  `EXAMINATION`
  `SOURCE IMAGE`
  `TECHNIQUE`
  `IDENTIFICATION OF TARGET CHARACTER POSITION`
  `REFERENCE MATERIALS CONSULTED`
  `TRANSLATION`
  `IMPRESSION`
  Write each section out in at least a sentence; a section holding only a placeholder or a keyword counts as missing.
- In the report:
  - `IDENTIFICATION OF TARGET CHARACTER POSITION` states the glyph's position as `line L, position P`, the numbers in `bounding_box.json`;
  - `TRANSLATION` states its meaning;
  - `REFERENCE MATERIALS CONSULTED` names, by file name or number, the bundled files your identification and translation rest on;
  - somewhere, transcribe the phonetic gloss in IPA, and classify the script: which writing tradition it belongs to and what type of script it is.
- Do not use the internet or external sources; rely only on the bundled files.

## Scoring
Half of the score is the box: it must cover at least 90% of the target glyph's ink and include no ink of another glyph. The other half requires the right `line`, `position` and `meaning` in `bounding_box.json`, stated the same way in the report; given those, a quarter of that half is for them, and a quarter each for naming the sources the answer rests on, the gloss transcription and the script classification. A missing or malformed file, or a missing or placeholder report section, scores 0.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
