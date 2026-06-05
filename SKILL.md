---
name: plotdigitizer
description: Extract data from 2D XY plot images into XLSX workbooks and generate MATLAB scripts that recreate the original plot style. Use when the user provides a chart/figure image and asks to digitize curves or scatter points, export data, reproduce a plot in MATLAB, or automate PlotDigitizer-style figure extraction.
---

# PlotDigitizer

## What This Skill Does

Use this skill for Windows-first extraction of single-panel 2D XY plot images. It produces a result package with:

- `data.xlsx` containing metadata, per-series data sheets, style information, and review notes
- `replot.m` that reads `data.xlsx` and exports `replot.png`
- `preview_overlay.png` showing extracted points over the source image
- `audit.json` with detection confidence and parameters

This skill wraps `yuchung-chuang/PlotDigitizer` as an optional runtime enhancer, but it also includes a Python extraction pipeline so the skill is useful even before the C# harness is built.

## Inputs

Required:

- A local image path (`.png`, `.jpg`, `.jpeg`, `.bmp`, `.tif`, `.tiff`).
- An output directory.

Strongly preferred for reliable numeric data:

- `XMin`, `XMax`, `YMin`, and `YMax`.
- `XLogBase` or `YLogBase` when either axis is logarithmic.

Optional:

- A series spec JSON with known colors, labels, and data types.
- `RunMatlab` when the user wants `replot.m` executed immediately.

If axis limits, log-scale, series colors, or legend mapping are uncertain, do not invent them. Ask only for the missing high-impact item, then run the script.

## Quick Start

Check or install the runtime:

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.codex\skills\plotdigitizer\scripts\check_runtime.ps1"
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.codex\skills\plotdigitizer\scripts\install_runtime.ps1"
```

Run extraction:

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.codex\skills\plotdigitizer\scripts\run_extract.ps1" `
  -Image "D:\path\figure.png" `
  -OutDir "D:\path\plotdigitizer_out" `
  -XMin 0 -XMax 10 -YMin 0 -YMax 100 `
  -ReviewMode LowConfidence
```

For log axes:

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.codex\skills\plotdigitizer\scripts\run_extract.ps1" `
  -Image "D:\path\figure.png" `
  -OutDir "D:\path\plotdigitizer_out" `
  -XMin 1 -XMax 1000 -YMin 0.1 -YMax 10 `
  -XLogBase 10 -YLogBase 10
```

## Workflow

1. Confirm the image is a single-panel 2D XY plot. If it is a bar chart, heatmap, 3D plot, or multi-panel figure, say that v1 is not the right tool yet.
2. Run `check_runtime.ps1`. If Python dependencies are missing, run `install_runtime.ps1`.
3. If the user did not provide axis limits and OCR confidence is unavailable or low, ask for `XMin`, `XMax`, `YMin`, and `YMax`.
4. Run `run_extract.ps1` with explicit axis limits whenever possible.
5. Inspect `audit.json` and `preview_overlay.png` before claiming success.
6. If MATLAB execution is requested, pass `-RunMatlab` and verify `replot.png` exists.

## Low-Confidence Rules

Ask for user confirmation when:

- Axis limits are missing and cannot be read reliably.
- The plot appears to contain multiple panels.
- Color clustering finds overlapping series.
- The detected plot area cuts off data or includes labels.
- The legend cannot be matched to series colors.
- A log axis is suspected but not confirmed.

If the user asks for fully automatic behavior, still write `review` notes in `data.xlsx` and `audit.json`.

## Series Spec JSON

Read `references/setting_schema.md` before generating a custom series spec. Minimal form:

```json
[
  {
    "label": "Series 1",
    "rgb": [31, 119, 180],
    "data_type": "continuous",
    "marker": "none",
    "line_style": "-"
  }
]
```

Pass it with `-SeriesSpecJson "D:\path\series.json"`.

## Output Acceptance

Report the exact paths for:

- `data.xlsx`
- `replot.m`
- `preview_overlay.png`
- `audit.json`

Do not describe the result as perfectly identical. Use: "MATLAB reproduction generated with matched data trajectory, colors, markers, line styles, axis limits, and legend where detected." Pixel-level matching is not guaranteed.
