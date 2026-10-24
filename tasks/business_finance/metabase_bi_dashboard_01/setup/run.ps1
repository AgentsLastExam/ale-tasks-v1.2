$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\business_finance\metabase_bi_dashboard_01\base'
$stagedInput = Join-Path $PSScriptRoot 'assets\original_input'
$target = 'C:\Users\User\metabase_bi_dashboard_01\base'
foreach ($path in @('requirements.md', 'output_schema.json')) {
    if (-not (Test-Path -LiteralPath "$stagedInput\$path")) { throw "Missing staged task dependency: $path" }
}
foreach ($path in @('input\metabase_credentials.txt', 'software\launch_metabase.bat', 'software\metabase.jar', 'software\app_db\metabase-app.mv.db', 'software\sample_business.sqlite')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
$java = 'C:\Program Files\Eclipse Adoptium\jre-21.0.10.7-hotspot\bin\java.exe'
if (-not (Test-Path -LiteralPath $java)) { throw 'Missing v1.1 Java runtime' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
foreach ($path in @('requirements.md', 'output_schema.json')) {
    Copy-Item -LiteralPath "$stagedInput\$path" -Destination "$target\input\$path" -Force
}
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
$requirements = "$target\input\requirements.md"
$originalOutput = 'C:\Users\User\Desktop\tasks\METABASE_DASHBOARD_01\output\dashboard_metrics.json'
$relocatedOutput = "$target\output\dashboard_metrics.json"
$text = [System.IO.File]::ReadAllText($requirements)
if (-not $text.Contains($originalOutput)) { throw 'The original requirements output path was not found' }
[System.IO.File]::WriteAllText($requirements, $text.Replace($originalOutput, $relocatedOutput), (New-Object System.Text.UTF8Encoding($false)))

# The copied Metabase app database still points to the original E: task tree.
# Change only that JDBC connection to the relocated, writable task-local SQLite
# file; otherwise dashboard edits would operate on a different input copy.
$database = "$target\software\app_db\metabase-app"
$original = "$source\software\sample_business.sqlite".Replace('\', '\\')
$replacement = "$target\software\sample_business.sqlite".Replace('\', '\\')
$sql = "UPDATE metabase_database SET details = REPLACE(details, '$original', '$replacement') WHERE name = 'Business Analytics' AND engine = 'sqlite';"
$query = "SELECT COUNT(*) FROM metabase_database WHERE name = 'Business Analytics' AND engine = 'sqlite' AND LOCATE('$replacement', details) > 0;"
$jdbc = "jdbc:h2:file:$database;USER=;PASSWORD="
$javaArgs = @('-cp', "$target\software\metabase.jar", 'org.h2.tools.Shell', '-url', $jdbc, '-sql', "$sql $query")
$result = & $java @javaArgs 2>&1
if ($LASTEXITCODE -ne 0) { throw "Could not repoint Metabase database: $result" }
if (($result -join "`n") -notmatch '(?m)^\s*1\s*$') { throw "Expected exactly one relocated Metabase connection; H2 returned: $result" }
