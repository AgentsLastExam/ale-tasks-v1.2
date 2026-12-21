# Output contract

Apply the cataloging rules to the supplied records. This document specifies
the output format and counting conventions.

## MARCXML

Preserve the leader, control fields, indicators, and unmodified bibliographic
content. Normalize OCLC identifiers in 035$a. Normalize an OCLC-owned 001 to
digits and retain 003=OCoLC; preserve a locally owned 001 and its 003 unchanged.
Normalize LCCN and ISBN values for matching; surrounding whitespace in data
subfields does not affect scoring. Field ordering across different tags and
ordering across different subfield codes do not affect scoring. Preserve the
order of repeated fields with the same tag and repeated subfields with the same
code. Keep active records in input order.

For RDA media/carrier evidence and conflicts, follow the `RDA carrier evidence
and precedence` section of each case's `cataloging_policy.md`. In particular,
`949$a=ONLINE` takes precedence over a printed-page `300$a`. Include the
`$2` vocabulary sources `rdacontent`, `rdamedia`, and `rdacarrier` in 336/337/338.

## Overlay decisions

Use the documented CSV columns. `record_id` is the original 001. `match_key` is
exactly `oclc`, `lccn`, or `isbn` for a match, `no_match` for a create, and
`duplicate_oclc` for a suppressed duplicate. For a suppressed duplicate, leave
`matched_instance_hrid` empty. Explain why each action was chosen in `reason`:
the inventory match, absence of a match, or duplicate relationship, as applicable.
Any key, value or instance you cite must support that decision. You need not
repeat identifiers or use a fixed sentence.

## Import plan

Use these profile names and list orders:

- `folioRelease`: `Sunflower R1 2025`
- `jobProfileName`: `LIS Legacy MARC Remediation Overlay`
- `matchProfiles`: `MARC 035$a OCLC to Instance`, `MARC 010$a LCCN to Instance`,
  `MARC 020$a ISBN to Instance`
- `actionProfiles`: `Update instance`, `Create instance`, `Create/update holdings`,
  `Create item`, `Modify SRS MARC`

`records` contains only active records in input order. Each record has exactly:

- `record_id`, `action`, `match_key`, `matched_instance_hrid`: as in the CSV.
- `source_record_id`: the matched inventory row's source ID, or an empty string.
- `instance`: `source`=`MARC`, `status`=`Cataloged`, and `title` from 245$a with
  trailing spaces, slash, colon, and period removed. Do not append 245$b.
- `holdings`: `source`=`MARC 949 mapping`, `callNumber` from 949$b, and
  `permanentLocationId` from the location map. Include `holdingsHrid` from the
  matched inventory row only for an update.
- `item`: `barcode` from 949$e, `materialTypeId` and `permanentLoanTypeId` from
  the location map, and `status`={`name`: `Available`}.
- `srs`: `normalizedOclc` and boolean `rdaConverted`. These summarize the
  remediation represented by the separately submitted MARCXML; do not embed XML.
  Set `rdaConverted` to `true` only if applying the RDA rules changes the
  record's 040$b/$e, removes 245$h, or changes its 336/337/338 content or
  indicators. For an already compliant record use `false`, even if identifiers
  or authority headings change. Equivalent reserialization is not a conversion.

JSON object key order and whitespace do not matter. The listed fields form a
benchmark interchange format, not a direct request body for a live FOLIO server.

## QA report

Use the nine count keys in `BUNDLE_MANIFEST.md`. Count each active record
with `rdaConverted=true` once in `rda_conversions`. On every batch,
`authority_replacements` counts the active records' 100, 700, and 650 fields to which an
`authority_map.csv` row was applied, including rows whose authorized form equals
the wrong form (they still add `$0`).

## Handoff memo

Include sections named `Decisions` and `Unresolved assumptions`, and name the
job, match, and action profiles used in the import plan. Describe the actual
remediation or overlay decisions and any assumptions in your own words. If
none remain, say so. Profile lists alone do not explain the work. Any counts
or identifiers you give must describe this batch; repeating the QA table is
not required. Markdown emphasis and soft line breaks are fine.
