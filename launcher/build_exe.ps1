# Compiles launcher/SEE_DC_Launcher.cs -> SEE_DC_Platform.exe using Windows built-in C# compiler.
$ErrorActionPreference = "Stop"
$PlatformRoot = Split-Path -Parent $PSScriptRoot
$Csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$Src = Join-Path $PSScriptRoot "SEE_DC_Launcher.cs"
$Out = Join-Path $PlatformRoot "SEE_DC_Platform.exe"

if (-not (Test-Path $Csc)) {
    throw "csc.exe not found at $Csc"
}

& $Csc /nologo /target:exe /optimize+ "/out:$Out" $Src
if ($LASTEXITCODE -ne 0) {
    throw "Compilation failed with exit code $LASTEXITCODE"
}
$sizeKb = [math]::Round((Get-Item $Out).Length / 1KB, 1)
Write-Host "Built $Out ($sizeKb KB)" -ForegroundColor Green
