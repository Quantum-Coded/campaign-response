# Runs the full pipeline: download -> Spark prep -> train -> Power BI exports -> results table
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
foreach ($step in "download_data", "prep_spark", "train", "export_powerbi", "write_results_md") {
    Write-Host "=== $step ==="
    python "src/$step.py"
    if ($LASTEXITCODE -ne 0) { throw "$step failed" }
}
