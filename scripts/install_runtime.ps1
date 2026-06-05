param(
    [string]$RuntimeRoot = (Join-Path $env:USERPROFILE ".codex\skill-runtimes\plotdigitizer"),
    [string]$UpstreamRef = "v2.1",
    [switch]$SkipUpstream,
    [switch]$SkipPython
)

$ErrorActionPreference = "Stop"
$SkillRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$ScriptsRoot = Join-Path $SkillRoot "scripts"
$UpstreamRoot = Join-Path $RuntimeRoot "upstream\PlotDigitizer"
$AutomationSource = Join-Path $RuntimeRoot "automation-src"
$AutomationBin = Join-Path $RuntimeRoot "bin\automation"
$VenvRoot = Join-Path $RuntimeRoot ".venv"
$WorkRoot = Join-Path $RuntimeRoot "work"
$CacheRoot = Join-Path $RuntimeRoot "cache"

function Write-Step([string]$Message) {
    Write-Host "[plotdigitizer] $Message"
}

function Require-Command([string]$Name, [string]$Purpose) {
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if (-not $cmd) {
        throw "Missing command '$Name' required for $Purpose."
    }
    return $cmd.Source
}

New-Item -ItemType Directory -Force -Path $RuntimeRoot, $WorkRoot, $CacheRoot | Out-Null

if (-not $SkipPython) {
    Write-Step "Preparing Python virtual environment."
    $python = Require-Command "python" "Python extraction dependencies"
    if (-not (Test-Path $VenvRoot)) {
        & $python -m venv $VenvRoot
    }
    $venvPython = Join-Path $VenvRoot "Scripts\python.exe"
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -r (Join-Path $ScriptsRoot "requirements.txt")
}

if (-not $SkipUpstream) {
    Write-Step "Preparing upstream PlotDigitizer source."
    $git = Get-Command git -ErrorAction SilentlyContinue
    if (-not (Test-Path $UpstreamRoot)) {
        if ($git) {
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $UpstreamRoot) | Out-Null
            try {
                & git clone --depth 1 --branch $UpstreamRef "https://github.com/yuchung-chuang/PlotDigitizer.git" $UpstreamRoot
            }
            catch {
                Write-Warning "Clone at ref '$UpstreamRef' failed. Retrying branch 'v2'."
                if (Test-Path $UpstreamRoot) {
                    Remove-Item -Recurse -Force -LiteralPath $UpstreamRoot
                }
                & git clone --depth 1 --branch "v2" "https://github.com/yuchung-chuang/PlotDigitizer.git" $UpstreamRoot
            }
        }
        else {
            throw "git is not available. Install Git or manually place PlotDigitizer at $UpstreamRoot."
        }
    }
    else {
        Write-Step "Upstream source already exists at $UpstreamRoot."
    }

    Write-Step "Preparing C# automation harness."
    New-Item -ItemType Directory -Force -Path $AutomationSource | Out-Null
    Copy-Item -Recurse -Force -Path (Join-Path $ScriptsRoot "automation-src\*") -Destination $AutomationSource

    $dotnet = Get-Command dotnet -ErrorAction SilentlyContinue
    if ($dotnet) {
        $project = Join-Path $AutomationSource "PlotDigitizer.Automation.csproj"
        & dotnet restore $project
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "dotnet restore failed. Python extraction will still work, but the C# harness was not restored."
        }
        else {
            & dotnet publish $project -c Release -o $AutomationBin
            if ($LASTEXITCODE -ne 0) {
                Write-Warning "dotnet publish failed. Python extraction will still work, but the C# harness was not built."
            }
        }
    }
    else {
        Write-Warning "dotnet was not found. Python extraction will still work, but the C# harness was not built."
    }
}

Write-Step "Runtime install finished."
& (Join-Path $ScriptsRoot "check_runtime.ps1") -RuntimeRoot $RuntimeRoot
