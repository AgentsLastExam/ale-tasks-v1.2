You are preparing a field-level CRF-to-SDTM mapping specification on Linux.

## Your Task
Create the Concomitant Medications mapping for study C4591001.

## Visible Inputs
- Task brief: `/media/user/data/agenthle/health_medicine/crf_sdtm_mapping_1/base/input/task_brief.md`
- Output contract: `/media/user/data/agenthle/health_medicine/crf_sdtm_mapping_1/base/input/output_contract.json`
- Source documents directory: `/media/user/data/agenthle/health_medicine/crf_sdtm_mapping_1/base/input/source_documents`
- Python runtime manifest: `/media/user/data/agenthle/health_medicine/crf_sdtm_mapping_1/base/input/runtime_env` (its packages are installed in the system Python)

The source documents include the sample CRF PDF, annotated CRF PDF, SDTM define.xml,
and an ADaM define.xml (ADaM datasets only, no CM or SUPPCM metadata). Use those files to
identify form fields and their target SDTM variables for `CM` and, where applicable,
`SUPPCM` supplemental qualifiers.

## Required Output
Save exactly one CSV file:

```text
/media/user/data/agenthle/health_medicine/crf_sdtm_mapping_1/base/output/cm_mapping.csv
```

The CSV must contain exactly these columns in this order:

```text
crf_form, crf_field_label, crf_item_or_placeholder, sdtm_dataset, sdtm_variable, role, origin, mapping_rule, controlled_terms_or_expected_values, goes_to_suppqual, notes
```

## Mapping Rules

Map every distinct annotated CM/SUPPCM target for the CM forms in the supplied aCRF, including numbered hidden dictionary fields and conditional follow-up controls. Include both targets when a field has multiple annotations. Include study-specific category/subcategory constants annotated at form-header level as separate rows; never attribute a header constant to a different numbered question. Exclude items marked NOT SUBMITTED, global identifiers such as STUDYID/DOMAIN/USUBJID, and XML-only variables with no annotation on these forms. A field's inclusion does not depend on whether its target origin is CRF, Assigned or Derived. Do not add SUPPQUAL infrastructure rows.

Use the descriptive form title and parenthesized short form code, omitting the C4591001 study prefix and Repeating Form suffix. Use the printed field label without its question number, response options or explanatory instructions. Use its bracketed placeholder text without the brackets; for a conditional field with no placeholder, repeat its visible label. For a header constant use crf_field_label=Form header constant and crf_item_or_placeholder=Header. Use the sample CRF to cross-check broken aCRF text. Case, punctuation, spacing and [hidden] markers do not affect source-text matching; letters/digits and field identity do. For missing letters in the printed aCRF or sample CRF, either the literal printed text on that form or its corrected spelling is accepted. A precise locator aCRF:<physical page>:<printed question number> may replace the label, the placeholder, or both even when the text is intact; append :1 for the unnumbered End Date follow-up, and use :header for a header constant. A locator identifies the source only, never the target or its metadata.

Use the following task role convention, not XML ItemRef Role Req/Exp/Perm: Identifier for source medication identifiers; Topic for the reported medication name; Grouping Qualifier for category/subcategory; Synonym Qualifier for a standardized dictionary name; Record Qualifier for numeric/text dose amounts; Variable Qualifier for dose units, frequency and route; Timing for dates and temporal reference points; Supplemental Qualifier for every SUPPCM mapping. Role case and spacing do not affect matching.

Use the target ItemDef Origin Type from sdtm_define.xml. For SUPPCM resolve QVAL through ValueListRef and the QNAM-specific WhereClause. Do not infer CRF origin merely from appearance on the aCRF, or Derived from date formatting. Use CRF, Assigned or Derived (case-insensitive); aCRF is an alias for CRF only. The separate ADaM file is not the authority for the SUPPCM value-level origin.

For form-restricted categories and annotated constants, give the complete set of encoded values shown for that form, not the broader study code list. Use a semicolon-separated list or JSON array of strings; order, letter case, spacing and balanced quotation marks around each value are ignored, but duplicates, empty members, extra or missing values are incorrect. For other linked code lists, including external dictionaries, write the exact CodeListOID from the applicable ItemDef rather than invented descriptions or unavailable dictionary entries. CodeListOID case and punctuation are significant. For datetime with no code list use ISO 8601 date/datetime (ISO 8601 datetime and ISO 8601 date/time are equivalent); with neither a code list nor an annotated constant use an empty cell. Put transfer conditions in mapping_rule.

mapping_rule and notes must be nonempty and field-specific. In each mapping_rule name the exact target (the qualifier name for supplemental rows) as a whole word and say how this field populates it, including the trigger for any conditional transfer. Concise assignments, pseudocode and equivalent conditions are welcome. Naming the target alone is not a rule. In notes point to the applicable form, page, field or specific SDTM XML metadata. A shared form or page citation can suffice with the row identity; filenames alone cannot. Grading is all or nothing: any clear wrong or missing transfer or omitted trigger fails. Only citation quality has a tolerance for review noise: more than a quarter of the notes on any one form lacking applicable evidence fails.

All required mappings and structured values must be correct, with no missing, extra or duplicate mappings. Keep the exact eleven-column header/order; standard CSV quoting, UTF-8 BOM and row order are accepted. Dataset names, target names and YES/NO flags are case-sensitive. A SUPPCM row's sdtm_variable is either its supplemental qualifier name (QNAM) or `QVAL` itself; with `QVAL`, the row's mapping_rule must name the QNAM. Apart from that choice, formatting normalization never substitutes one source field or SDTM variable for another.

## Example Row

The row below illustrates the CSV format only: its form and field are invented and are not part
of this study's mapping.

```csv
crf_form,crf_field_label,crf_item_or_placeholder,sdtm_dataset,sdtm_variable,role,origin,mapping_rule,controlled_terms_or_expected_values,goes_to_suppqual,notes
CONCOMITANT MEDICATIONS - EXAMPLE (CONMED EX),Indication,Indication for Medication,CM,CMINDC,Record Qualifier,CRF,Map the reported indication to CMINDC as collected.,,NO,"aCRF page 99, item 3 annotates Indication for Medication to CMINDC; sdtm_define.xml IT.CM.CMINDC."
```

## Constraints
- Produce a mapping specification only, not subject-level records or XPT datasets.
- Do not modify files under `/media/user/data/agenthle/health_medicine/crf_sdtm_mapping_1/base/input`.
- Use the visible task files only; do not use external web sources.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
