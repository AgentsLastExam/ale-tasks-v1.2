# SaaS one-pager historical oracle audit

A separate Astra-low run for variant 0 reports 1.0 at task revision
`sha256:92995b8b91b5b4ed8b766542db54981f0660f9935e2fd73f56591adf4e9fe743`.
Its record and retained working files are under
`gs://ale-unified-logs-1-1/codex/gpt-6-astra_reasoning-low/business_finance__saas_onepager_brand_refresh_instance_1/v0/20261017_013259/`.
The run retained a 147,558-byte editable `draft.pptx` (SHA-256
`2ad7baa1d9db564af0a32a2171a2d417df3ee3686745c24351c31c2bd335c570`),
its build script and its LibreOffice UNO export script, but not the final
PPTX/PNG. The trajectory says the final files were saved and exported from
that draft in Windows LibreOffice, with one slide, one chart and one table.
Its recorded 1.0 is the historical run's score; it is not proof of a score
for later exports.

The draft passes the frozen scorer's structure gate and scores 1.0 for all
four deterministic dimensions: text, numeric, chart and placement. A local
LibreOffice 26.2 export of the draft, using the same UNO export method and
1152 × 2048 pixel dimensions, produced a new PPTX and PNG. The original
scorer likewise gives all four deterministic dimensions 1.0 for that pair;
scripted all-YES and all-NO visual responses give 1.0 and 0.6 respectively.
These scripted visual responses do not establish a real visual score. The
local files are newly exported artifacts, not the historical final files;
Windows LibreOffice rendering remains untested. A subsequent live visual
comparison is recorded below; the existing reference-copy fixture remains the
published partial-credit oracle.

The original reference-copy fixture misses the preserved chart title and the
complete middle KPI label under the deterministic scorer. The original
reference also replaces several pieces of copy that the scorer's visual prompt
explicitly says to preserve, so inserting text invisibly or changing only one
file would not establish a faithful solution.

The historical draft is the `origin_log/codex/draft.pptx` object below that
run prefix. Its retained `origin_log/codex/render_onepager.py` has SHA-256
`eedd0fe50bc6e22b3535db39eb0d484ccf4971a535acf91cfacb156ad192180d`.
It opens the draft with LibreOffice UNO, saves a PowerPoint 2007 XML document
using `Impress MS PowerPoint 2007 XML`, and exports the first draw page via
`GraphicExportFilter` with PNG dimensions 1152 × 2048. The local trial used
that script with only paths and the UNO connection adapted to its isolated
headless Linux LibreOffice 26.2.6.3 session.

The newly generated private trial assets are:

| Task asset path | Bytes | SHA-256 |
| --- | ---: | --- |
| `oracle/assets/edited_onepager.pptx` | 143,975 | `a11609591dc19e48926d664d98d11b22b81168556cf03f808d22827beb0396a6` |
| `oracle/assets/edited_onepager.png` | 318,475 | `856b0b2652ca2c65aead39d9631c24318af62d11404819d1de199635d0168737` |

These paths describe the intended private oracle placement, not published
assets. The trial output is temporary and its bytes can vary with LibreOffice
version, fonts, platform and timestamps. The original scorer run used the
frozen `c53bb8d57a8cb456db207377a9901bcefb364ec1` implementation and
authenticated reference inputs. Its score summary for the local pair was:

| Check | Result |
| --- | ---: |
| Structure gate | pass |
| Text | 1.0 |
| Numeric | 1.0 |
| Chart | 1.0 |
| Placement | 1.0 |
| All scripted visual YES | 1.0 |
| All scripted visual NO | 0.6 |

That initial local trial used scripted responses. The reference-copy fixture
remains the current oracle; no asset was replaced or uploaded.

## Live visual protocol comparison

A later local comparison sent the same candidate and protected reference
crops to GPT-6 Astra with high reasoning. It used 24 requests: 12 through the
frozen scorer’s chat-completions YES/NO transport and 12 through the ALE
`AleRegionJudge` and `ale_verify` Responses structured-rubric transport. Both
used the frozen scorer’s questions and context; the transport framing and
response format differ. Calls used the same candidate and reference crop
bytes, checked by SHA-256 for every question. Automatic transport retries were
disabled for the comparison; the original request used temperature 0. The
candidate and reference image hashes are those above and in the task materializer.
The frozen scorer and the migrated scorer have the same SHA-256,
`7365b146886c806610933839ede5c6f313e3471182e2d3db55ed4726f173c4bd`.
The comparison calls that scorer directly with each judge, rather than running
either task's full entrypoint. The sanitized
[comparison record](saas-onepager-live-visual-comparison-20261020.json) retains
the crop hashes, individual results and request count.

Both protocols returned YES for each of the ten region questions: header,
headline, hero, KPI cards, feature cards, chart, testimonial, pricing, CTA/QR
and footer. Both also returned YES for the whole-page polish and tone
questions. Text, numeric, chart and placement each scored 1.0; the resulting
visual and combined scores were 1.0 in both runs. This is one paired
comparison, not a guarantee that future model judgments will agree.

The original input concept image was unavailable locally, so the anti-copy
gate was skipped. This result therefore does not establish a complete original
entrypoint score or ALE/QEMU result. The candidate remains a new Linux export
of the historical draft, not the historical final output; Windows LibreOffice
rendering and a Windows task run have not been tested. No asset was replaced
or uploaded. The comparison record contains no credentials or image data.
