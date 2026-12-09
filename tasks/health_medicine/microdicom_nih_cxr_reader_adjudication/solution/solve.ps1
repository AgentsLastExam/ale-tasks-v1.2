# The reference outcome, the three files of tests\assets\reference, written where the agent saves
# its result: each case's reader whose box lies on the NIH-annotated lesion, with the NIH box as
# the final box. This proves the verifier awards full credit, not that the cases can be read in
# this environment; the env-agent-tools case checks MicroDicom and Python as the agent, and the
# per-case overlays tests\assets\cohort\make_cohort.py renders for review show that each answer
# is visible on the image.
$ErrorActionPreference = 'Stop'
$output = 'E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\output'
Copy-Item -Path .\assets\reference\* -Destination $output
