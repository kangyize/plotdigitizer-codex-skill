#!/usr/bin/env python
"""Extract 2D XY plot data and generate XLSX + MATLAB reproduction files."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable


def require_deps() -> tuple[Any, Any, Any, Any, Any]:
    missing: list[str] = []
    try:
        import numpy as np
    except Exception:
        np = None
        missing.append("numpy")
    try:
        from PIL import Image, ImageDraw
    except Exception:
        Image = ImageDraw = None
        missing.append("pillow")
    try:
        import cv2
    except Exception:
        cv2 = None
        missing.append("opencv-python")
    try:
        from openpyxl import Workbook
    except Exception:
        Workbook = None
        missing.append("openpyxl")
    try:
        from jinja2 import Environment, FileSystemLoader
    except Exception:
        Environment = FileSystemLoader = None
        missing.append("jinja2")
    if missing:
        print("Missing Python packages: " + ", ".join(missing), file=sys.stderr)
        print("Run scripts/install_runtime.ps1 first.", file=sys.stderr)
        sys.exit(2)
    return np, Image, ImageDraw, cv2, Workbook, Environment, FileSystemLoader


np, Image, ImageDraw, cv2, Workbook, Environment, FileSystemLoader = require_deps()


@dataclass
class AxisLimits:
    xmin: float
    xmax: float
    ymin: float
    ymax: float
    xlog_base: float = 0.0
    ylog_base: float = 0.0
    xlabel: str = "X"
    ylabel: str = "Y"

    @property
    def complete(self) -> bool:
        vals = [self.xmin, self.xmax, self.ymin, self.ymax]
        return all(math.isfinite(v) for v in vals) and self.xmin != self.xmax and self.ymin != self.ymax

    @property
    def xscale(self) -> str:
        return "log" if self.xlog_base > 0 else "linear"

    @property
    def yscale(self) -> str:
        return "log" if self.ylog_base > 0 else "linear"


@dataclass
class PlotArea:
    left: int
    top: int
    right: int
    bottom: int
    confidence: float

    @property
    def width(self) -> int:
        return max(1, self.right - self.left)

    @property
    def height(self) -> int:
        return max(1, self.bottom - self.top)

    def clamp(self, width: int, height: int) -> "PlotArea":
        left = max(0, min(self.left, width - 2))
        top = max(0, min(self.top, height - 2))
        right = max(left + 1, min(self.right, width))
        bottom = max(top + 1, min(self.bottom, height))
        return PlotArea(left, top, right, bottom, self.confidence)

    def to_json(self) -> dict[str, Any]:
        return {
            "left": self.left,
            "top": self.top,
            "right": self.right,
            "bottom": self.bottom,
            "width": self.width,
            "height": self.height,
            "confidence": round(self.confidence, 4),
        }


@dataclass
class SeriesSpec:
    label: str
    rgb: tuple[int, int, int]
    tolerance: float = 52.0
    data_type: str = "auto"
    line_style: str = "-"
    marker: str = "none"
    line_width: float = 1.5
    marker_size: float = 6.0


@dataclass
class ExtractedSeries:
    label: str
    sheet: str
    rgb: tuple[int, int, int]
    color_norm: tuple[float, float, float]
    data_type: str
    line_style: str
    marker: str
    line_width: float
    marker_size: float
    points: list[tuple[float, float, float, float]]
    confidence: float
    review: list[str] = field(default_factory=list)

    @property
    def label_escaped(self) -> str:
        return self.label.replace("'", "''")


def parse_args() -> argparse.Namespace:
    default_runtime_root = Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".codex" / "skill-runtimes" / "plotdigitizer"
    parser = argparse.ArgumentParser(description="Extract 2D XY plot data from an image.")
    parser.add_argument("--image", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--runtime-root", default=str(default_runtime_root))
    parser.add_argument("--review-mode", choices=["LowConfidence", "Always", "Off"], default="LowConfidence")
    parser.add_argument("--data-type", choices=["auto", "continuous", "discrete"], default="auto")
    parser.add_argument("--xmin", type=float)
    parser.add_argument("--xmax", type=float)
    parser.add_argument("--ymin", type=float)
    parser.add_argument("--ymax", type=float)
    parser.add_argument("--xlog-base", type=float, default=0.0)
    parser.add_argument("--ylog-base", type=float, default=0.0)
    parser.add_argument("--series-spec-json")
    parser.add_argument("--allow-pixel-fallback", action="store_true")
    parser.add_argument("--max-series", type=int, default=8)
    parser.add_argument("--prefer-harness", action="store_true")
    return parser.parse_args()


def load_image(path: Path) -> Any:
    image = Image.open(path).convert("RGB")
    return np.asarray(image), image


def luminance(rgb: Any) -> Any:
    return (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]).astype(np.float32)


def detect_plot_area(rgb: Any) -> tuple[PlotArea, list[str]]:
    h, w = rgb.shape[:2]
    gray = luminance(rgb)
    dark = gray < 120
    review: list[str] = []

    # Prefer long dark axes in the likely left/bottom areas.
    col_score = dark.sum(axis=0)
    row_score = dark.sum(axis=1)
    left_candidates = np.arange(max(1, int(w * 0.04)), max(2, int(w * 0.45)))
    bottom_candidates = np.arange(max(1, int(h * 0.45)), max(2, int(h * 0.96)))

    if len(left_candidates) == 0 or len(bottom_candidates) == 0:
        return PlotArea(0, 0, w, h, 0.1), ["Image is too small for robust plot-area detection."]

    left = int(left_candidates[np.argmax(col_score[left_candidates])])
    bottom = int(bottom_candidates[np.argmax(row_score[bottom_candidates])])
    left_strength = float(col_score[left]) / max(1, h)
    bottom_strength = float(row_score[bottom]) / max(1, w)

    # Right and top are estimated from visible colored/dark data inside the axes.
    content = (gray < 245) & np.indices((h, w))[0].__lt__(bottom + 2) & np.indices((h, w))[1].__gt__(left - 2)
    ys, xs = np.where(content)
    if len(xs) < 10:
        review.append("Could not detect enough non-background content; using most of the image as plot area.")
        return PlotArea(int(w * 0.08), int(h * 0.08), int(w * 0.95), int(h * 0.9), 0.2), review

    # Exclude tick labels by limiting to the area above the likely x-axis and right of the likely y-axis.
    inside = (xs >= left) & (ys <= bottom)
    xs_inside = xs[inside]
    ys_inside = ys[inside]
    if len(xs_inside) < 10:
        xs_inside, ys_inside = xs, ys

    right = int(np.percentile(xs_inside, 99.5))
    top = int(np.percentile(ys_inside, 0.5))

    # If a top or right border line is visible, prefer it.
    possible_right = np.arange(max(left + 10, int(w * 0.45)), max(left + 11, int(w * 0.98)))
    if len(possible_right) > 0:
        r = int(possible_right[np.argmax(col_score[possible_right])])
        if col_score[r] > 0.25 * (bottom - top):
            right = r

    possible_top = np.arange(max(1, int(h * 0.03)), max(2, min(bottom - 10, int(h * 0.55))))
    if len(possible_top) > 0:
        t = int(possible_top[np.argmax(row_score[possible_top])])
        if row_score[t] > 0.25 * (right - left):
            top = t

    if right <= left + 20 or bottom <= top + 20:
        review.append("Detected plot area is too small; falling back to content bounds.")
        left = int(max(0, np.percentile(xs, 1)))
        right = int(min(w, np.percentile(xs, 99)))
        top = int(max(0, np.percentile(ys, 1)))
        bottom = int(min(h, np.percentile(ys, 99)))

    confidence = min(1.0, max(0.1, (left_strength + bottom_strength) / 0.7))
    if confidence < 0.5:
        review.append("Axis-line confidence is low; verify plot_area in audit.json.")
    return PlotArea(left, top, right, bottom, confidence).clamp(w, h), review


def read_series_specs(path: str | None) -> list[SeriesSpec] | None:
    if not path:
        return None
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    specs: list[SeriesSpec] = []
    for i, item in enumerate(raw, start=1):
        rgb = tuple(int(v) for v in item["rgb"])
        specs.append(
            SeriesSpec(
                label=str(item.get("label", f"series_{i}")),
                rgb=(rgb[0], rgb[1], rgb[2]),
                tolerance=float(item.get("tolerance", 52.0)),
                data_type=str(item.get("data_type", "auto")).lower(),
                line_style=str(item.get("line_style", "-")),
                marker=str(item.get("marker", "none")),
                line_width=float(item.get("line_width", 1.5)),
                marker_size=float(item.get("marker_size", 6.0)),
            )
        )
    return specs


def auto_series_specs(crop: Any, max_series: int, default_data_type: str) -> tuple[list[SeriesSpec], list[str]]:
    review: list[str] = []
    hsv = cv2.cvtColor(crop, cv2.COLOR_RGB2HSV)
    sat = hsv[..., 1]
    val = hsv[..., 2]
    colored = (sat > 45) & (val > 35) & (val < 250)
    pixels = crop[colored]

    if len(pixels) < 30:
        gray = luminance(crop)
        dark = gray < 90
        pixels = crop[dark]
        review.append("No strong colored series found; falling back to dark-pixel extraction.")

    if len(pixels) == 0:
        return [], review + ["No extractable series color was detected."]

    quant = (pixels // 32).astype(np.int32)
    packed = quant[:, 0] * 64 + quant[:, 1] * 8 + quant[:, 2]
    values, counts = np.unique(packed, return_counts=True)
    order = np.argsort(counts)[::-1]

    specs: list[SeriesSpec] = []
    used: list[tuple[int, int, int]] = []
    for idx in order:
        if len(specs) >= max_series:
            break
        key = values[idx]
        mask = packed == key
        color = np.median(pixels[mask], axis=0)
        rgb = tuple(int(round(v)) for v in color)
        if is_background_like(rgb):
            continue
        if any(color_distance(rgb, u) < 55 for u in used):
            continue
        used.append(rgb)
        specs.append(
            SeriesSpec(
                label=f"series_{len(specs) + 1}",
                rgb=rgb,
                tolerance=58.0,
                data_type=default_data_type,
            )
        )

    if not specs:
        review.append("Color clustering found content but could not isolate usable series colors.")
    return specs, review


def is_background_like(rgb: tuple[int, int, int]) -> bool:
    r, g, b = rgb
    if max(rgb) > 235 and min(rgb) > 210:
        return True
    if max(rgb) - min(rgb) < 18 and max(rgb) > 160:
        return True
    return False


def color_distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return float(math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b))))


def make_color_mask(crop: Any, spec: SeriesSpec) -> Any:
    target = np.array(spec.rgb, dtype=np.float32)
    diff = crop.astype(np.float32) - target
    dist = np.sqrt(np.sum(diff * diff, axis=2))
    mask = dist <= spec.tolerance
    # Reduce isolated noise while preserving thin curves.
    kernel = np.ones((2, 2), np.uint8)
    return cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, kernel).astype(bool)


def guess_data_type(mask: Any) -> str:
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    if count <= 1:
        return "continuous"
    areas = stats[1:, cv2.CC_STAT_AREA]
    if len(areas) == 0:
        return "continuous"
    large_components = int(np.sum(areas >= 4))
    if large_components >= 5 and np.median(areas) >= 6 and large_components < mask.shape[1] * 0.25:
        return "discrete"
    return "continuous"


def extract_points(mask: Any, data_type: str) -> list[tuple[float, float]]:
    if data_type == "discrete":
        count, labels, stats, centroids = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
        pts: list[tuple[float, float]] = []
        for i in range(1, count):
            area = stats[i, cv2.CC_STAT_AREA]
            if area < 2:
                continue
            x, y = centroids[i]
            pts.append((float(x), float(y)))
        pts.sort(key=lambda p: (p[0], p[1]))
        return pts

    pts = []
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return pts
    for x in sorted(set(int(v) for v in xs)):
        yvals = ys[xs == x]
        if len(yvals) == 0:
            continue
        pts.append((float(x), float(np.median(yvals))))
    return pts


def pixel_to_data(
    point: tuple[float, float],
    area: PlotArea,
    axis: AxisLimits,
) -> tuple[float, float, float, float]:
    px, py = point
    fx = px / max(1.0, area.width - 1)
    fy = py / max(1.0, area.height - 1)

    if axis.xlog_base > 0:
        if axis.xmin <= 0 or axis.xmax <= 0:
            raise ValueError("Log-scaled X axis requires positive XMin and XMax.")
        log_min = math.log(axis.xmin, axis.xlog_base)
        log_max = math.log(axis.xmax, axis.xlog_base)
        x = axis.xlog_base ** (log_min + fx * (log_max - log_min))
    else:
        x = axis.xmin + fx * (axis.xmax - axis.xmin)

    if axis.ylog_base > 0:
        if axis.ymin <= 0 or axis.ymax <= 0:
            raise ValueError("Log-scaled Y axis requires positive YMin and YMax.")
        log_min = math.log(axis.ymin, axis.ylog_base)
        log_max = math.log(axis.ymax, axis.ylog_base)
        y = axis.ylog_base ** (log_max - fy * (log_max - log_min))
    else:
        y = axis.ymax - fy * (axis.ymax - axis.ymin)

    return x, y, px + area.left, py + area.top


def build_axis(args: argparse.Namespace, area: PlotArea) -> tuple[AxisLimits, list[str], bool]:
    vals = [args.xmin, args.xmax, args.ymin, args.ymax]
    review: list[str] = []
    if all(v is not None for v in vals):
        return (
            AxisLimits(
                float(args.xmin),
                float(args.xmax),
                float(args.ymin),
                float(args.ymax),
                float(args.xlog_base or 0),
                float(args.ylog_base or 0),
            ),
            review,
            False,
        )

    review.append("Axis limits were not fully supplied. Numeric x/y values need user confirmation.")
    if args.allow_pixel_fallback:
        axis = AxisLimits(0.0, float(area.width - 1), 0.0, float(area.height - 1), 0.0, 0.0)
        review.append("Using pixel-coordinate fallback because --allow-pixel-fallback was set.")
        return axis, review, True

    axis = AxisLimits(float("nan"), float("nan"), float("nan"), float("nan"))
    return axis, review, False


def extract_series(
    crop: Any,
    area: PlotArea,
    axis: AxisLimits,
    specs: list[SeriesSpec],
) -> tuple[list[ExtractedSeries], list[str]]:
    review: list[str] = []
    extracted: list[ExtractedSeries] = []
    for i, spec in enumerate(specs, start=1):
        mask = make_color_mask(crop, spec)
        nonzero = int(mask.sum())
        if nonzero < 3:
            review.append(f"{spec.label}: no pixels matched RGB {spec.rgb}.")
            continue
        dtype = spec.data_type
        if dtype == "auto":
            dtype = guess_data_type(mask)
        pts_px = extract_points(mask, dtype)
        if len(pts_px) < 2:
            review.append(f"{spec.label}: only {len(pts_px)} points extracted.")
        points = [pixel_to_data(p, area, axis) for p in pts_px]
        color_norm = tuple(v / 255.0 for v in spec.rgb)
        marker = spec.marker
        line_style = spec.line_style
        if dtype == "discrete":
            if marker == "none":
                marker = "o"
            line_style = "none"
        elif marker == "":
            marker = "none"
        confidence = min(1.0, max(0.1, len(points) / 100.0))
        extracted.append(
            ExtractedSeries(
                label=spec.label,
                sheet=f"series_{i}",
                rgb=spec.rgb,
                color_norm=color_norm,
                data_type=dtype,
                line_style=line_style,
                marker=marker,
                line_width=spec.line_width,
                marker_size=spec.marker_size,
                points=points,
                confidence=confidence,
            )
        )
    return extracted, review


def write_workbook(path: Path, image_path: Path, image_shape: tuple[int, int, int], area: PlotArea, axis: AxisLimits,
                   series: list[ExtractedSeries], review: list[str], status: str, confidence: float) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "metadata"
    rows = [
        ("source_image", str(image_path)),
        ("image_width", image_shape[1]),
        ("image_height", image_shape[0]),
        ("status", status),
        ("confidence", confidence),
        ("plot_left", area.left),
        ("plot_top", area.top),
        ("plot_right", area.right),
        ("plot_bottom", area.bottom),
        ("xmin", axis.xmin),
        ("xmax", axis.xmax),
        ("ymin", axis.ymin),
        ("ymax", axis.ymax),
        ("xscale", axis.xscale),
        ("yscale", axis.yscale),
    ]
    for row in rows:
        ws.append(row)

    style_ws = wb.create_sheet("style")
    style_ws.append(["sheet", "label", "rgb", "matlab_color", "data_type", "line_style", "marker", "line_width", "marker_size", "point_count", "confidence"])
    for s in series:
        style_ws.append([
            s.sheet,
            s.label,
            ",".join(str(v) for v in s.rgb),
            "[" + " ".join(f"{v:.8f}" for v in s.color_norm) + "]",
            s.data_type,
            s.line_style,
            s.marker,
            s.line_width,
            s.marker_size,
            len(s.points),
            s.confidence,
        ])

    review_ws = wb.create_sheet("review")
    review_ws.append(["item"])
    for item in review:
        review_ws.append([item])

    for s in series:
        data_ws = wb.create_sheet(s.sheet)
        data_ws.append(["x", "y", "pixel_x", "pixel_y"])
        for x, y, px, py in s.points:
            data_ws.append([x, y, px, py])

    wb.save(path)


def write_audit(path: Path, image_path: Path, area: PlotArea, axis: AxisLimits, series: list[ExtractedSeries],
                review: list[str], status: str, confidence: float) -> None:
    payload = {
        "status": status,
        "confidence": confidence,
        "source_image": str(image_path),
        "plot_area": area.to_json(),
        "axis_limits": {
            "xmin": axis.xmin,
            "xmax": axis.xmax,
            "ymin": axis.ymin,
            "ymax": axis.ymax,
            "xscale": axis.xscale,
            "yscale": axis.yscale,
        },
        "review_items": review,
        "series": [
            {
                "label": s.label,
                "sheet": s.sheet,
                "rgb": s.rgb,
                "data_type": s.data_type,
                "line_style": s.line_style,
                "marker": s.marker,
                "line_width": s.line_width,
                "marker_size": s.marker_size,
                "point_count": len(s.points),
                "confidence": s.confidence,
            }
            for s in series
        ],
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def write_preview(path: Path, base_image: Any, area: PlotArea, series: list[ExtractedSeries]) -> None:
    img = base_image.copy()
    draw = ImageDraw.Draw(img)
    draw.rectangle([area.left, area.top, area.right, area.bottom], outline=(255, 0, 0), width=2)
    for s in series:
        color = tuple(int(v) for v in s.rgb)
        for _, _, px, py in s.points[:: max(1, len(s.points) // 1000)]:
            x = int(round(px))
            y = int(round(py))
            draw.line([x - 2, y, x + 2, y], fill=color, width=1)
            draw.line([x, y - 2, x, y + 2], fill=color, width=1)
    img.save(path)


def write_matlab(path: Path, template_dir: Path, axis: AxisLimits, series: list[ExtractedSeries], area: PlotArea) -> None:
    env = Environment(loader=FileSystemLoader(str(template_dir)), autoescape=False, trim_blocks=False, lstrip_blocks=False)
    tmpl = env.get_template("matlab_template.m.j2")
    content = tmpl.render(
        axis=axis,
        series=series,
        show_legend=any(s.label for s in series),
        fig_width=max(560, min(1200, area.width + 180)),
        fig_height=max(420, min(1000, area.height + 160)),
    )
    path.write_text(content, encoding="utf-8")


def maybe_run_harness(args: argparse.Namespace, image_path: Path, out_dir: Path, review: list[str]) -> None:
    if not args.prefer_harness:
        return
    exe = Path(args.runtime_root) / "bin" / "automation" / "PlotDigitizer.Automation.exe"
    if not exe.exists():
        review.append("C# harness was requested but is not built; Python extraction was used.")
        return
    req = {
        "imagePath": str(image_path),
        "outputPath": str(out_dir / "harness_series.json"),
    }
    req_path = out_dir / "harness_request.json"
    req_path.write_text(json.dumps(req, indent=2), encoding="utf-8")
    try:
        subprocess.run([str(exe), "--request", str(req_path), "--output", str(out_dir / "harness_series.json")],
                       check=False, capture_output=True, text=True)
    except Exception as exc:
        review.append(f"C# harness invocation failed: {exc}")


def main() -> int:
    args = parse_args()
    image_path = Path(args.image).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    review: list[str] = []
    rgb, pil_image = load_image(image_path)
    area, area_review = detect_plot_area(rgb)
    review.extend(area_review)
    maybe_run_harness(args, image_path, out_dir, review)

    axis, axis_review, pixel_fallback = build_axis(args, area)
    review.extend(axis_review)
    if not axis.complete:
        status = "needs_review"
        confidence = min(0.35, area.confidence)
        write_audit(out_dir / "audit.json", image_path, area, axis, [], review, status, confidence)
        if args.review_mode != "Off":
            print("Axis limits are required for numeric data extraction.", file=sys.stderr)
            print("Please rerun with -XMin -XMax -YMin -YMax, or use -AllowPixelFallback.", file=sys.stderr)
            return 3

    crop = rgb[area.top:area.bottom, area.left:area.right, :]
    specs = read_series_specs(args.series_spec_json)
    if specs is None:
        specs, spec_review = auto_series_specs(crop, args.max_series, args.data_type)
        review.extend(spec_review)

    if not specs:
        status = "failed"
        confidence = 0.1
        write_audit(out_dir / "audit.json", image_path, area, axis, [], review, status, confidence)
        return 4

    try:
        series, series_review = extract_series(crop, area, axis, specs)
    except ValueError as exc:
        review.append(str(exc))
        write_audit(out_dir / "audit.json", image_path, area, axis, [], review, "needs_review", 0.3)
        return 5
    review.extend(series_review)

    if not series:
        write_audit(out_dir / "audit.json", image_path, area, axis, [], review, "failed", 0.1)
        return 6

    confidence = round(float(np.mean([area.confidence] + [s.confidence for s in series])), 4)
    if pixel_fallback:
        confidence = min(confidence, 0.45)
    status = "ok" if confidence >= 0.55 and not pixel_fallback else "needs_review"

    write_workbook(out_dir / "data.xlsx", image_path, rgb.shape, area, axis, series, review, status, confidence)
    write_audit(out_dir / "audit.json", image_path, area, axis, series, review, status, confidence)
    write_preview(out_dir / "preview_overlay.png", pil_image, area, series)
    write_matlab(out_dir / "replot.m", Path(__file__).resolve().parent, axis, series, area)

    print(json.dumps({
        "status": status,
        "confidence": confidence,
        "workbook": str(out_dir / "data.xlsx"),
        "matlab": str(out_dir / "replot.m"),
        "overlay": str(out_dir / "preview_overlay.png"),
        "audit": str(out_dir / "audit.json"),
        "review_items": review,
    }, indent=2, ensure_ascii=False))
    return 0 if status == "ok" or args.review_mode == "Off" else 0


if __name__ == "__main__":
    raise SystemExit(main())
