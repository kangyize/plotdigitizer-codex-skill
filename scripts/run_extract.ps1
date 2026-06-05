param(
    [Parameter(Mandatory = $true)]
    [string]$Image,

    [Parameter(Mandatory = $true)]
    [string]$OutDir,

    [ValidateSet("LowConfidence", "Always", "Off")]
    [string]$ReviewMode = "LowConfidence",

    [double]$XMin = [double]::NaN,
    [double]$XMax = [double]::NaN,
    [double]$YMin = [double]::NaN,
    [double]$YMax = [double]::NaN,
    [double]$XLogBase = 0,
    [double]$YLogBase = 0,

    [string]$SeriesSpecJson = "",
    [string]$RuntimeRoot = (Join-Path $env:USERPROFILE ".codex\skill-runtimes\plotdigitizer"),
    [switch]$RunMatlab,
    [switch]$AllowPixelFallback,
    [ValidateSet("auto", "continuous", "discrete")]
    [string]$DataType = "auto"
)

$ErrorActionPreference = "Stop"
$SkillRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Python = Join-Path $RuntimeRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $Image)) {
    throw "Image not found: $Image"
}

if (-not (Test-Path $Python)) {
    Write-Warning "PlotDigitizer runtime Python venv is missing."
    Write-Host "Run this first:"
    Write-Host "powershell -ExecutionPolicy Bypass -File `"$SkillRoot\scripts\install_runtime.ps1`""
    exit 2
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$argsList = @(
    (Join-Path $SkillRoot "scripts\extract_plot.py"),
    "--image", $Image,
    "--out-dir", $OutDir,
    "--runtime-root", $RuntimeRoot,
    "--review-mode", $ReviewMode,
    "--data-type", $DataType
)

if (-not [double]::IsNaN($XMin)) { $argsList += @("--xmin", $XMin.ToString([Globalization.CultureInfo]::InvariantCulture)) }
if (-not [double]::IsNaN($XMax)) { $argsList += @("--xmax", $XMax.ToString([Globalization.CultureInfo]::InvariantCulture)) }
if (-not [double]::IsNaN($YMin)) { $argsList += @("--ymin", $YMin.ToString([Globalization.CultureInfo]::InvariantCulture)) }
if (-not [double]::IsNaN($YMax)) { $argsList += @("--ymax", $YMax.ToString([Globalization.CultureInfo]::InvariantCulture)) }
if ($XLogBase -gt 0) { $argsList += @("--xlog-base", $XLogBase.ToString([Globalization.CultureInfo]::InvariantCulture)) }
if ($YLogBase -gt 0) { $argsList += @("--ylog-base", $YLogBase.ToString([Globalization.CultureInfo]::InvariantCulture)) }
if ($SeriesSpecJson) { $argsList += @("--series-spec-json", $SeriesSpecJson) }
if ($AllowPixelFallback) { $argsList += "--allow-pixel-fallback" }

& $Python @argsList
$extractExit = $LASTEXITCODE
if ($extractExit -ne 0) {
    exit $extractExit
}

if ($RunMatlab) {
    $replot = Join-Path $OutDir "replot.m"
    if (-not (Test-Path $replot)) {
        throw "MATLAB script not found after extraction: $replot"
    }

    $matlabCandidates = @(
        "D:\Program Files\MATLAB\bin\matlab.exe",
        "C:\Program Files\MATLAB\R2026a\bin\matlab.exe",
        "C:\Program Files\MATLAB\R2025b\bin\matlab.exe"
    )
    $matlab = $matlabCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $matlab) {
        $cmd = Get-Command matlab -ErrorAction SilentlyContinue
        if ($cmd) { $matlab = $cmd.Source }
    }
    if (-not $matlab) {
        throw "MATLAB executable was not found. Run replot.m manually from $OutDir."
    }

    $matlabDir = $OutDir.Replace("\", "/")
    & $matlab -batch "cd('$matlabDir'); replot"
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}

Write-Host "PlotDigitizer extraction complete."
Write-Host "Workbook: $(Join-Path $OutDir 'data.xlsx')"
Write-Host "MATLAB:   $(Join-Path $OutDir 'replot.m')"
Write-Host "Overlay:  $(Join-Path $OutDir 'preview_overlay.png')"
Write-Host "Audit:    $(Join-Path $OutDir 'audit.json')"
