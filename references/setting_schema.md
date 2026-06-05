# PlotDigitizer Extraction Schema

## PowerShell Interface

`run_extract.ps1` accepts:

- `-Image`: required source image path.
- `-OutDir`: required output directory.
- `-ReviewMode`: `LowConfidence`, `Always`, or `Off`.
- `-XMin`, `-XMax`, `-YMin`, `-YMax`: numeric axis limits.
- `-XLogBase`, `-YLogBase`: optional positive log bases, usually `10`.
- `-SeriesSpecJson`: optional JSON file describing series styles.
- `-RunMatlab`: run generated `replot.m` after extraction.

## Series Spec JSON

Use this when automatic color or legend detection is not reliable:

```json
[
  {
    "label": "Method A",
    "rgb": [31, 119, 180],
    "tolerance": 48,
    "data_type": "continuous",
    "line_style": "-",
    "marker": "none",
    "line_width": 1.5,
    "marker_size": 6
  }
]
```

Fields:

- `label`: MATLAB legend text and workbook sheet label.
- `rgb`: target color in 0-255 RGB.
- `tolerance`: Euclidean RGB tolerance. Default is `52`.
- `data_type`: `continuous`, `discrete`, or `auto`.
- `line_style`: MATLAB line style, such as `-`, `--`, `:`, `-.`, or `none`.
- `marker`: MATLAB marker, such as `o`, `s`, `^`, `d`, `x`, or `none`.
- `line_width`: MATLAB line width. Default is `1.5`.
- `marker_size`: MATLAB marker size. Default is `6`.

## Workbook Output

`data.xlsx` contains:

- `metadata`: source path, image size, plot area, axis limits, axis scale, extraction mode, confidence.
- `style`: per-series RGB, MATLAB normalized color, line style, marker, line width, marker size, point count.
- `review`: warnings, assumptions, and low-confidence notes.
- `series_1`, `series_2`, ...: `x`, `y`, `pixel_x`, `pixel_y`.

## Audit Output

`audit.json` contains:

- `status`: `ok`, `needs_review`, or `failed`.
- `confidence`: total confidence from 0 to 1.
- `review_items`: strings that should be shown to the user when important.
- `plot_area`: pixel rectangle in source image coordinates.
- `axis_limits`: numeric limits used for coordinate conversion.
- `series`: per-series label, RGB, data type, style, point count, and confidence.

## MATLAB Output

`replot.m` must be saved next to `data.xlsx`. It should:

- Read each `series_*` sheet from `data.xlsx`.
- Use detected or supplied RGB color, line style, marker, line width, and marker size.
- Set `XLim`, `YLim`, `XScale`, and `YScale`.
- Add legend only when labels are available.
- Export `replot.png` at 300 dpi.
