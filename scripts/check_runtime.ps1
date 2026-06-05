param(
    [string]$RuntimeRoot = (Join-Path $env:USERPROFILE ".codex\skill-runtimes\plotdigitizer"),
    [switch]$Json
)

$SkillRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$VenvPython = Join-Path $RuntimeRoot ".venv\Scripts\python.exe"
$AutomationExe = Join-Path $RuntimeRoot "bin\automation\PlotDigitizer.Automation.exe"
$UpstreamCore = Join-Path $RuntimeRoot "upstream\PlotDigitizer\PlotDigitizer.Core\PlotDigitizer.Core.csproj"
$RequiredScripts = @(
    "extract_plot.py",
    "run_extract.ps1",
    "install_runtime.ps1",
    "matlab_template.m.j2"
)

$status = [ordered]@{
    skill_root = $SkillRoot
    runtime_root = $RuntimeRoot
    skill_files_ok = $true
    runtime_exists = Test-Path $RuntimeRoot
    python_venv = Test-Path $VenvPython
    python_packages_ok = $false
    upstream_core = Test-Path $UpstreamCore
    automation_harness = Test-Path $AutomationExe
    issues = @()
}

foreach ($script in $RequiredScripts) {
    $path = Join-Path (Join-Path $SkillRoot "scripts") $script
    if (-not (Test-Path $path)) {
        $status.skill_files_ok = $false
        $status.issues += "Missing skill script: $script"
    }
}

if ($status.python_venv) {
    $check = @"
import importlib.util, sys
mods = ["numpy", "openpyxl", "PIL", "cv2", "jinja2"]
missing = [m for m in mods if importlib.util.find_spec(m) is None]
if missing:
    print("missing=" + ",".join(missing))
    sys.exit(2)
print("packages=ok")
"@
    $tmp = Join-Path $env:TEMP ("plotdigitizer_check_" + [guid]::NewGuid().ToString("N") + ".py")
    Set-Content -Path $tmp -Value $check -Encoding UTF8
    try {
        $out = & $VenvPython $tmp 2>&1
        if ($LASTEXITCODE -eq 0) {
            $status.python_packages_ok = $true
        }
        else {
            $status.issues += ($out -join "`n")
        }
    }
    finally {
        Remove-Item -Force -LiteralPath $tmp -ErrorAction SilentlyContinue
    }
}
else {
    $status.issues += "Python venv is missing. Run install_runtime.ps1."
}

if (-not $status.automation_harness) {
    $status.issues += "C# automation harness is missing. Python extraction can still run."
}

if ($Json) {
    $status | ConvertTo-Json -Depth 6
}
else {
    $status.GetEnumerator() | ForEach-Object {
        if ($_.Key -ne "issues") {
            Write-Host ("{0}: {1}" -f $_.Key, $_.Value)
        }
    }
    if ($status.issues.Count -gt 0) {
        Write-Host "issues:"
        $status.issues | ForEach-Object { Write-Host ("- " + $_) }
    }
}

if (-not $status.skill_files_ok -or -not $status.python_packages_ok) {
    exit 2
}

exit 0
