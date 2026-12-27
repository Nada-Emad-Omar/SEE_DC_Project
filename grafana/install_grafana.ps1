# Download and extract portable Grafana OSS (Windows amd64) into tools/ (gitignored).
# Uses curl.exe (resumable) + tar.exe (fast extraction). Zero admin rights required.
param(
    [string]$Version = "11.4.0"
)
$ErrorActionPreference = "Stop"
$PlatformRoot = Split-Path -Parent $PSScriptRoot
$ToolsDir = Join-Path $PlatformRoot "tools"
New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null

$ZipName = "grafana-$Version.windows-amd64.zip"
$ZipPath = Join-Path $ToolsDir $ZipName
$Url = "https://dl.grafana.com/oss/release/$ZipName"

Write-Host "Downloading Grafana OSS $Version from $Url ..." -ForegroundColor Cyan
curl.exe -L --fail --retry 3 -C - --progress-bar -o $ZipPath $Url
if ($LASTEXITCODE -ne 0) { throw "Download failed with exit code $LASTEXITCODE" }

Write-Host "Extracting $ZipName ..." -ForegroundColor Cyan
tar.exe -xf $ZipPath -C $ToolsDir
if ($LASTEXITCODE -ne 0) { throw "Extraction failed with exit code $LASTEXITCODE" }

Remove-Item $ZipPath -Force
Write-Host "Grafana OSS $Version installed under $ToolsDir" -ForegroundColor Green
