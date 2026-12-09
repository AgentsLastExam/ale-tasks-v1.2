# Calibration case: the right readers' own boxes written the way a PowerShell route writes TSVs,
# Export-Csv -Delimiter "`t" -NoTypeInformation -Encoding UTF8, run here in the VM: every field
# and header quoted, CRLF line ends and, from Windows PowerShell 5.1, a UTF-8 byte-order mark.
# assets\selection.tsv names each case's reader; the boxes are read from the readers' files.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$base = 'E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base'
$out = "$base\output"
$selection = @(Import-Csv -LiteralPath (Join-Path $here 'assets\selection.tsv') -Delimiter "`t")
$drafts = @{}
foreach ($reader in 'reader_a', 'reader_b') {
    foreach ($row in Import-Csv -LiteralPath "$base\input\${reader}_annotations.tsv" -Delimiter "`t") {
        $drafts["$($row.case_id)|$reader"] = $row
    }
}
New-Item -ItemType Directory -Force -Path $out | Out-Null
$export = @{ Delimiter = "`t"; NoTypeInformation = $true; Encoding = 'UTF8' }
$selection | ForEach-Object {
    $box = $drafts["$($_.case_id)|$($_.selected_reader)"]
    [pscustomobject]@{ case_id = $_.case_id; selected_reader = $_.selected_reader; final_x = $box.x
        final_y = $box.y; final_width = $box.width; final_height = $box.height }
} | Export-Csv -LiteralPath "$out\adjudicated_boxes.tsv" @export
$selection | ForEach-Object {
    [pscustomobject]@{ case_id = $_.case_id; selected_reader = $_.selected_reader
        disagreement_type = 'box_disagreement'
        resolution_basis = 'Selected box lies on the opacity; the other reader''s box lies on normal structures.' }
} | Export-Csv -LiteralPath "$out\adjudication_log.tsv" @export
$selection | ForEach-Object {
    [pscustomobject]@{ case_id = $_.case_id; final_finding_label = 'Atelectasis'
        final_impression_label = 'positive_for_atelectasis' }
} | Export-Csv -LiteralPath "$out\final_impressions.tsv" @export
