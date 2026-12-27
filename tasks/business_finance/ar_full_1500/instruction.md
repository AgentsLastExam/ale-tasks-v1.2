Task Type:
- Full pipeline (retrieve + parse + structure output), with file verification.

Goal:
- Retrieve every report listed in /media/user/data/agenthle/business_finance/ar_full_1500/base/input/file_list.txt from the local announcement archive /media/user/data/agenthle/business_finance/ar_full_1500/base/input/announcements/.
- Extract core technical personnel data.
- Output one consolidated Excel file.

Input Files:
1) /media/user/data/agenthle/business_finance/ar_full_1500/base/input/file_list.txt
   - UTF-8 text file, one PDF filename per line.
   - `<证券代码>_<股票简称>_<YYYY>年年报.pdf` is the issuer's annual report for fiscal year YYYY; `<证券代码>_<股票简称>_招股说明书.pdf` is its IPO prospectus.
   - `a0630前未上市_[<证券代码>_]<股票简称>_招股说明书.pdf` is the prospectus of a company that was not listed by 2025-06-30; four of them have no code in the name, and the archive files those under the code East Money gives the application.
   - `a_688086_退市紫金_<YYYY>年年报.pdf` are the annual reports of 688086, since delisted (its short name is now 退市紫晶).
2) /media/user/data/agenthle/business_finance/ar_full_1500/base/input/announcements/
   - A snapshot of East Money's (东方财富) announcement listings for these issuers, taken on 2026-11-19 and limited to the announcements about their annual reports for fiscal years 2019–2024 (every edition, with the summaries, English versions and correction notices published alongside) and about their IPO prospectuses (the final prospectus, the notices and the last review draft published before it; for an issuer with no final prospectus by 2025-07-31, every review draft and preliminary prospectus).
   - `index.csv` (UTF-8): one row per announcement with 证券代码, 证券简称 (the issuer's short name in the listing today), 公告日期 (publication date), 公告标题, 公告类型 (East Money's category, which is not always accurate) and 文件 (the PDF, relative to `announcements/`).
   - `pdf/`: the PDFs.

Which file each file_list entry is (the archive as of 2025-07-31):
- The PDF contents determine whether an announcement is a full text, not its title or category. There is one exception to the same-day tie rule below: if the first full annual report on the latest eligible date is mislabeled as a summary and the next full report is correctly titled, either of those two full uploads is acceptable. An actual summary never qualifies. Otherwise the index order governs, even for two very similar full texts.
- `..._YYYY年年报.pdf`: the complete Chinese text of the issuer's annual report for fiscal year YYYY, not a summary (摘要), an English or abridged (简版) edition, or a correction or supplement notice. Of the editions published on or before 2025-07-31 (the original and any re-issued 修订版, 更正版, 更新版, 更正后 and so on), take the one with the latest 公告日期 (if several share that date, the one listed first in index.csv, which lists the later upload first); editions published after 2025-07-31 do not count.
- `..._招股说明书.pdf`: the final IPO prospectus (首次公开发行股票并在科创板上市招股说明书, or 九号公司's 公开发行存托凭证并在科创板上市招股说明书), not a review draft (申报稿, 上会稿, 注册稿), a draft for another board, or a notice. If the issuer published several editions of it on or before 2025-07-31 (an original and a 更正版, for example), take the one with the latest 公告日期, and of several published that day the one listed first in index.csv, as for annual reports. If the issuer published no final prospectus on or before 2025-07-31, take the latest of its review drafts and preliminary prospectuses (招股意向书) published by then, by the same rule.

Software Provided:
- Python 3.12 (`python3`) with PyMuPDF, pdfplumber, pdfminer.six, pypdf, pandas, openpyxl and XlsxWriter; poppler-utils (`pdftotext`, `pdftoppm`).
- There is no network access.

Output Files:
1) /media/user/data/agenthle/business_finance/ar_full_1500/base/output/downloads/
   - Copy each selected PDF here under its name in file_list.txt (1,500 files). Copy the files: symbolic links are not collected.
2) /media/user/data/agenthle/business_finance/ar_full_1500/base/output/final_dataset.xlsx
   - One sheet.
   - One row per person.
   - Exactly these columns (exact names, any order, no others and no index column):
     识别码, 证券代码, 股票简称, 姓名, 性别, 年龄, 国籍, 最高学历, 简历,
     2019薪酬, 2020薪酬, 2021薪酬, 2022薪酬, 2023薪酬, 2024薪酬,
     2019持股, 2020持股, 2021持股, 2022持股, 2023持股, 2024持股.

Roster:
- One row for every person whom the issuer's prospectus or any of its listed annual reports designates as core technical personnel (核心技术人员), including people who joined or left during 2019–2024, and nobody else: directors, supervisors and executives who are not core technical personnel are not included.
- Include designations in notes and change histories, including people who left before the prospectus date. Reconcile identities across filings, even if the two names of a person appear in different years. Take every value from the files selected above.

Data Rules:
- `识别码` (Identifier) format:
  - Build as: `股票简称 + 姓名` (no separator), with `股票简称` as it appears in file_list.txt.
  - Use `股票简称` for the company part (do NOT use `证券代码`).
  - Example: if company is `某公司` and person is `张三`, then `识别码` is `某公司张三`.
- `股票简称`: as it appears in file_list.txt, not index.csv's 证券简称, which is the issuer's short name today and differs for some issuers.
- `证券代码`: the six-digit code (for an issuer not listed by the cutoff, the code its file_list entry or the archive gives it); `姓名`: as printed in the documents; `性别`: 男 or 女.
- A person whom the documents give both a foreign and a Chinese name may be named, in `姓名` and likewise in `识别码`, by either name alone, either name with the other in brackets, or both run together: for `JOHN SMITH` and `张三`, any of `JOHN SMITH`, `张三`, `JOHN SMITH（张三）`, `张三（JOHN SMITH）`, `JOHN SMITH张三` and `张三JOHN SMITH`. It is still one row per person.
- `年龄` means the person's age in 2024: 2024 minus the year of birth the documents state (born in 1980 → 44).
- `国籍`: the country only, e.g. 中国, 美国, 新加坡.
- `最高学历` code mapping:
  - 1 = PhD (博士)
  - 2 = Master (硕士, including MBA and EMBA; 研究生学历 without a doctorate)
  - 3 = Bachelor (本科)
  - 4 = Associate (大专)
  - 5 = Other / Undisclosed
  - Code the highest level the documents state, whether as 学历 or as a degree (学位): 本科学历 with a 硕士学位 is 2; a postdoctoral post (博士后) implies a doctorate, so 1; a doctorate still in progress (博士在读) is not one.
- Output format requirement for `最高学历`:
  - Use numeric code values only (1/2/3/4/5).
  - `1` and `1.0` are treated as the same numeric value.
  - Text labels like `博士` / `硕士` are not accepted in this column.
- `简历`: the person's biography entry as one of the selected files prints it, copied whole: in the prospectus, the paragraph or paragraphs that introduce the person among the directors, supervisors, senior management and core technical personnel; in an annual report, the person's entry in the 主要工作经历 table. Any one file's entry is accepted.
- `YYYY薪酬`: the person's total pre-tax remuneration from the company for fiscal year YYYY (报告期内从公司获得的税前报酬总额), in 万元, from the YYYY annual report; for a year before the issuer's first listed annual report, the prospectus's figure for that year.
- `YYYY持股`: the 年末持股数 (shares held at the end of YYYY) that the YYYY annual report's table of holdings and pay of directors, supervisors, senior management and core technical personnel (董事、监事、高级管理人员和核心技术人员持股变动及报酬情况) prints for the person, as printed (some issuers include indirect holdings in that column), in shares (股); where the YYYY report does not list the person, the YYYY+1 report's 年初持股数.
- Convert units where a table uses others (元 → 万元, 万股 → 股).
- Try to fill each required field from evidence as completely as possible. Where there is no listed annual report at all, use the prospectus for individual pay. The opening-balance fallback also applies when there is no listed report for YYYY.
- Record a disclosed zero as 0. Use NaN (or leave the cell empty) only when the value cannot be reliably found. An aggregate alone does not give an individual's pay.
- For numeric output values, keep at least 3 decimal places (0.001 precision) when applicable.

Scoring:
- Two halves of 50 points each. Every error costs 5 points, so ten errors in a half leave that half at 0.
- Files: each file_list entry that is missing from `downloads/` or is not byte for byte the file the rule above selects is one error.
- Workbook: the complete roster and all fields are required. Verification samples both cells and rosters; it does not check every person or field. Each mismatched sampled cell is one error, including a missing row or column even for an undisclosed target. Samples include annual-report pay, individual prospectus pay across 2019–2024, closing and opening balances, and disclosed zero versus undisclosed values.
- For seven undisclosed issuers, membership is checked against the roster across their listed filings. Each missing person costs one error unless already charged for missing sampled cells, in which case only those cell errors apply. A keyed person with an inconsistent issuer or name in these rosters costs one identity error for discrepancies not already checked as sampled cells. Each extra person in the checked rosters or known non-core person elsewhere costs one error, not two if both checks apply.
- Each sheet beyond the first, each missing or extra column, each populated row missing its identifier and each repeated person (including another documented name form) costs one error. The first row for a person is used. File, cell and roster measurements are reported separately. Issuer coverage is diagnostic: omitting a checked issuer costs the missing-person and cell errors above, not a separate issuer penalty.
- Text is compared after Unicode NFKC normalization and with all whitespace removed, so line breaks and spaces inside a value do not matter; `识别码` and `姓名` also ignore letter case and accept every form of a two-name person's name listed above, and `国籍` also accepts the country followed by 籍 or 国籍 (中国籍, 中国国籍). Numeric differences must be strictly less than 0.01; numeric `证券代码` values compare exactly as numbers, and application codes containing letters compare as text.
- `简历` must equal a whole entry after that normalization and after removing a leading list number (such as 1、, （1） or ①) and then a leading name (in any of those forms, with 先生 or 女士 and the punctuation mark after it). Page headers, footers and page numbers that fall inside an entry are not part of it.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
