# Start Portable Grafana OSS provisioned with SEE DC Supabase PostgreSQL & dashboards.
# Secrets from .env (or ../iot_db/.env) are parsed strictly IN MEMORY and NEVER printed!
param(
    [int]$Port = 3000,
    [switch]$OpenBrowser,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$PlatformRoot = Split-Path -Parent $PSScriptRoot
$ToolsDir = Join-Path $PlatformRoot "tools"
$ProvDir = Join-Path $PlatformRoot "grafana\provisioning"
$DashDir = (Join-Path $PlatformRoot "grafana\dashboards").Replace("\", "/")
$DataDir = Join-Path $PlatformRoot "logs\grafana_data"
$LogDir  = Join-Path $PlatformRoot "logs\grafana_logs"

# Locate Grafana executable (Grafana 10+/11+/12+/13+ uses grafana.exe server or grafana-server.exe)
$GrafanaExe = $null
$GrafanaHome = $null
if (Test-Path $ToolsDir) {
    $candidates = Get-ChildItem -Path $ToolsDir -Recurse -Include "grafana-server.exe","grafana.exe" -ErrorAction SilentlyContinue |
        Where-Object { $_.Directory.Name -eq "bin" } |
        Sort-Object Name -Descending
    foreach ($c in $candidates) {
        $GrafanaExe = $c.FullName
        $GrafanaHome = $c.Directory.Parent.FullName
        break
    }
}
if (-not $GrafanaExe) {
    Write-Error "Grafana OSS binary not found under $ToolsDir. Run the download step first."
    exit 1
}

# Load DATABASE_URL strictly in memory from .env or ../iot_db/.env
$DbUrl = $env:DATABASE_URL
if (-not $DbUrl) {
    foreach ($ef in @((Join-Path $PlatformRoot ".env"), (Join-Path (Split-Path -Parent $PlatformRoot) "iot_db\.env"))) {
        if (Test-Path $ef) {
            foreach ($line in Get-Content $ef) {
                if ($line -match '^\s*DATABASE_URL\s*=\s*(.+?)\s*$') {
                    $DbUrl = $Matches[1].Trim('"').Trim("'")
                    break
                }
            }
        }
        if ($DbUrl) { break }
    }
}
if (-not $DbUrl) {
    Write-Error "DATABASE_URL not found in environment, .env, or ../iot_db/.env."
    exit 1
}

# Parse postgresql://user:pass@host:port/dbname?... cleanly using Uri
$uri = [System.Uri]$DbUrl
$userInfo = $uri.UserInfo
$colonIdx = $userInfo.IndexOf(":")
if ($colonIdx -lt 0) {
    Write-Error "DATABASE_URL is missing user:password format."
    exit 1
}
$env:SUPABASE_DB_USER     = [System.Uri]::UnescapeDataString($userInfo.Substring(0, $colonIdx))
$env:SUPABASE_DB_PASSWORD = [System.Uri]::UnescapeDataString($userInfo.Substring($colonIdx + 1))
$env:SUPABASE_DB_HOST     = $uri.Host
$env:SUPABASE_DB_PORT     = if ($uri.Port -gt 0) { "$($uri.Port)" } else { "5432" }
$dbPath = $uri.AbsolutePath.TrimStart("/")
$env:SUPABASE_DB_NAME     = if ($dbPath) { $dbPath } else { "postgres" }
$env:SEE_DC_DASHBOARDS_DIR = $DashDir

$env:GF_PATHS_HOME         = $GrafanaHome
$env:GF_PATHS_PROVISIONING = $ProvDir
$env:GF_PATHS_DATA         = $DataDir
$env:GF_PATHS_LOGS         = $LogDir
$env:GF_SERVER_HTTP_PORT      = "$Port"
$env:GF_SERVER_HTTP_ADDR      = "127.0.0.1"
$env:GF_USERS_ALLOW_SIGN_UP   = "false"
# Local-only dashboard access (bound strictly to 127.0.0.1) — opens straight into Grafana with NO login page!
$env:GF_AUTH_ANONYMOUS_ENABLED    = "true"
$env:GF_AUTH_ANONYMOUS_ORG_NAME   = "Main Org."
$env:GF_AUTH_ANONYMOUS_ORG_ROLE   = "Admin"
$env:GF_AUTH_DISABLE_LOGIN_FORM   = "true"
$env:GF_AUTH_BASIC_ENABLED        = "false"
$env:GF_SECURITY_ADMIN_USER       = "admin"
if (-not $env:GF_SECURITY_ADMIN_PASSWORD) {
    $env:GF_SECURITY_ADMIN_PASSWORD = "admin"
}
$env:GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH = (Join-Path $PlatformRoot "grafana\dashboards\see_dc_live_monitoring.json")

New-Item -ItemType Directory -Force -Path $DataDir, $LogDir | Out-Null

Write-Host "Grafana Home : $GrafanaHome" -ForegroundColor Cyan
Write-Host "Provisioning : $ProvDir" -ForegroundColor Cyan
Write-Host "Dashboards   : $DashDir" -ForegroundColor Cyan
Write-Host "DB Target    : $($env:SUPABASE_DB_HOST):$($env:SUPABASE_DB_PORT)/$($env:SUPABASE_DB_NAME) (password redacted: YES)" -ForegroundColor Cyan
Write-Host "URL          : http://127.0.0.1:$Port  (NO login required — localhost only)" -ForegroundColor Green

if ($DryRun) {
    Write-Host "DRY RUN OK — environment configured without starting server." -ForegroundColor Yellow
    exit 0
}

if ($OpenBrowser) {
    Start-Job -ScriptBlock {
        param($u)
        Start-Sleep -Seconds 4
        Start-Process $u
    } -ArgumentList "http://127.0.0.1:$Port/d/see-dc-live-v1" | Out-Null
}

Set-Location $GrafanaHome
if ((Split-Path -Leaf $GrafanaExe) -ieq "grafana.exe") {
    & $GrafanaExe server --homepath $GrafanaHome
} else {
    & $GrafanaExe --homepath $GrafanaHome
}
