# PlotDigitizer Codex Skill

Extract data from single-panel 2D XY plot images into Excel workbooks and generate MATLAB scripts that reproduce the plot trajectory, markers, colors, line styles, axes, and legend where detected.

This skill is Windows-first and includes:

- `SKILL.md` for Codex skill routing.
- `scripts/run_extract.ps1` for extraction.
- `scripts/install_runtime.ps1` for Python dependency and optional upstream PlotDigitizer setup.
- `scripts/extract_plot.py` for the built-in Python extraction pipeline.
- `references/setting_schema.md` for series style JSON.

## Install

Copy or clone this repository to:

```powershell
$env:USERPROFILE\.codex\skills\plotdigitizer
```

Then prepare the runtime:

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.codex\skills\plotdigitizer\scripts\install_runtime.ps1"
```

## Quick Use

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.codex\skills\plotdigitizer\scripts\run_extract.ps1" `
  -Image "D:\path\figure.png" `
  -OutDir "D:\path\plotdigitizer_out" `
  -XMin 0 -XMax 1 -YMin 0 -YMax 50 `
  -ReviewMode LowConfidence
```

Outputs:

- `data.xlsx`
- `replot.m`
- `preview_overlay.png`
- `audit.json`

For charts with overlapping colors or difficult legends, provide explicit axis limits and, when possible, a series spec JSON.
