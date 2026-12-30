#!/usr/bin/env python3
"""
visual_diff_ruler.py - Quantitative OpenCV + Concept-Grid 3D Visual Diagnostic Ruler

Gives AI 3D modeling agents an objective pixel- and silhouette-level ruler so
iterative refinement converges measurably without burning context tokens:
  1. Silhouette mask extraction + Silhouette IoU / Dice + Red/Blue mass-error overlay
  2. Calibrated ZONA-style coordinate grid (A..N x 1..N), vertical tick ruler, and landmark highlight box
  3. Aligned RGB + Canny-edge (and optional Z-depth) difference heatmaps
  4. Automatic top-K localized defect detection & zoomed Ref / Prev / Curr crops labeled by grid cell
  5. Multi-angle regression guard + locked-camera anti-cheat verification + holdout pass tagging
  6. Compact 1-image-per-round diagnostic dashboard + JSON ledger (Principle 22: Guard Context)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _col_label(idx: int) -> str:
    """Convert 0-based column index to spreadsheet-style label (A..Z, AA..)."""
    out = ""
    n = idx
    while True:
        out = chr(ord("A") + (n % 26)) + out
        n = n // 26 - 1
        if n < 0:
            break
    return out


def parse_grid_cell(spec: Optional[str], grid_n: int) -> Optional[Tuple[int, int]]:
    """Parse cell specifier like 'C6' (1-based row) or '2,5' (0-based col,row) -> (col, row)."""
    if not spec or grid_n <= 0:
        return None
    s = spec.strip().upper()
    m = re.match(r"^([A-Z]+)(\d+)$", s)
    if m:
        col = 0
        for ch in m.group(1):
            col = col * 26 + (ord(ch) - ord("A") + 1)
        col -= 1
        row = int(m.group(2)) - 1
        if 0 <= col < grid_n and 0 <= row < grid_n:
            return (col, row)
        raise ValueError(f"Grid cell {spec!r} outside {grid_n}x{grid_n} grid")
    m2 = re.match(r"^(\d+)\s*,\s*(\d+)$", s)
    if m2:
        col, row = int(m2.group(1)), int(m2.group(2))
        if 0 <= col < grid_n and 0 <= row < grid_n:
            return (col, row)
        raise ValueError(f"Grid cell {spec!r} outside {grid_n}x{grid_n} grid")
    raise ValueError(f"Invalid grid cell {spec!r}; expected e.g. 'C6' or '2,5'")


def _load_rgba(path: Path) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    """Load image as (RGB uint8 HxWx3, optional alpha uint8 HxW)."""
    raw = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if raw is None:
        raise FileNotFoundError(f"Could not read image: {path}")
    if raw.ndim == 2:
        rgb = cv2.cvtColor(raw, cv2.COLOR_GRAY2RGB)
        return rgb, None
    if raw.shape[2] == 4:
        rgb = cv2.cvtColor(raw[:, :, :3], cv2.COLOR_BGR2RGB)
        alpha = raw[:, :, 3]
        return rgb, alpha
    rgb = cv2.cvtColor(raw[:, :, :3], cv2.COLOR_BGR2RGB)
    return rgb, None


def _resize_to(img: np.ndarray, size_wh: Tuple[int, int], nearest: bool = False) -> np.ndarray:
    interp = cv2.INTER_NEAREST if nearest else cv2.INTER_AREA
    return cv2.resize(img, size_wh, interpolation=interp)


def extract_silhouette_mask(
    rgb: np.ndarray,
    alpha: Optional[np.ndarray] = None,
    bg_tolerance: int = 28,
) -> np.ndarray:
    """
    Extract a clean binary foreground silhouette mask (uint8 values 0 or 255).

    Uses the alpha channel directly when meaningful transparency exists (e.g. Blender
    `film_transparent=True` renders). Otherwise estimates background color from the
    4 border strips in CIE Lab space and removes border-connected background pixels
    so dark hair or bright highlights inside the subject are preserved.
    """
    h, w = rgb.shape[:2]
    if alpha is not None:
        transparent_frac = float(np.mean(alpha < 128))
        if transparent_frac > 0.02 and transparent_frac < 0.995:
            return np.where(alpha >= 128, 255, 0).astype(np.uint8)

    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    border_px = max(2, min(h, w) // 40)
    border = np.concatenate(
        [
            lab[:border_px, :, :].reshape(-1, 3),
            lab[-border_px:, :, :].reshape(-1, 3),
            lab[:, :border_px, :].reshape(-1, 3),
            lab[:, -border_px:, :].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_color = np.median(border, axis=0)
    dist = np.linalg.norm(lab - bg_color[None, None, :], axis=-1)

    # Adaptive floor based on border variance so subtle studio gradients stay background
    border_dist = np.linalg.norm(border - bg_color[None, :], axis=-1)
    adaptive_thresh = max(float(bg_tolerance), float(np.percentile(border_dist, 95)) * 1.4 + 6.0)
    bg_candidate = (dist <= adaptive_thresh).astype(np.uint8)

    # Only mark background pixels connected to the image frame border
    num_labels, labels = cv2.connectedComponents(bg_candidate, connectivity=4)
    border_labels = set(np.unique(labels[0, :]).tolist())
    border_labels.update(np.unique(labels[-1, :]).tolist())
    border_labels.update(np.unique(labels[:, 0]).tolist())
    border_labels.update(np.unique(labels[:, -1]).tolist())
    border_labels.discard(0)

    if border_labels:
        bg_mask = np.isin(labels, list(border_labels))
    else:
        bg_mask = bg_candidate.astype(bool)

    fg = (~bg_mask).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, kernel)
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, kernel)
    return fg


def compute_silhouette_metrics(ref_mask: np.ndarray, cur_mask: np.ndarray) -> Dict[str, Any]:
    """Compute IoU, Dice, excess (false positive), and missing (false negative) mass ratios."""
    r = ref_mask > 0
    c = cur_mask > 0
    inter = int(np.sum(r & c))
    union = int(np.sum(r | c))
    ref_area = int(np.sum(r))
    cur_area = int(np.sum(c))
    excess = int(np.sum(c & ~r))
    missing = int(np.sum(r & ~c))

    iou = float(inter / union) if union > 0 else 1.0
    dice = float((2 * inter) / (ref_area + cur_area)) if (ref_area + cur_area) > 0 else 1.0
    denom = max(ref_area, 1)
    return {
        "silhouette_iou": round(iou, 4),
        "silhouette_dice": round(dice, 4),
        "excess_ratio": round(excess / denom, 4),
        "missing_ratio": round(missing / denom, 4),
        "ref_area_px": ref_area,
        "render_area_px": cur_area,
    }


def render_silhouette_delta(ref_mask: np.ndarray, cur_mask: np.ndarray) -> np.ndarray:
    """
    Create RGB visualization of silhouette alignment:
      - Dark slate background
      - White: matched overlap
      - Red/Orange: excess 3D geometry (present in render, absent in ref)
      - Cyan/Blue: missing 3D geometry (present in ref, absent in render)
    """
    h, w = ref_mask.shape[:2]
    vis = np.full((h, w, 3), (18, 22, 28), dtype=np.uint8)
    r = ref_mask > 0
    c = cur_mask > 0
    vis[r & c] = (232, 236, 242)
    vis[c & ~r] = (235, 76, 66)   # Excess 3D mass
    vis[r & ~c] = (64, 156, 255)  # Missing 3D mass
    return vis


def compute_diff_map(
    ref_rgb: np.ndarray,
    cur_rgb: np.ndarray,
    ref_mask: np.ndarray,
    cur_mask: np.ndarray,
    ref_depth: Optional[np.ndarray] = None,
    cur_depth: Optional[np.ndarray] = None,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    Compute aligned error map (float32 HxW in [0, 1]) combining silhouette discrepancy,
    Lab perceptual color diff, and Canny edge discrepancy (+ optional depth diff).
    """
    union = (ref_mask > 0) | (cur_mask > 0)
    ref_lab = cv2.cvtColor(ref_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    cur_lab = cv2.cvtColor(cur_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    lab_diff = np.linalg.norm(ref_lab - cur_lab, axis=-1) / 100.0
    lab_diff = np.clip(lab_diff, 0.0, 1.0)

    # Edge contour discrepancy (captures bangs, seams, jawline, brow ridges)
    ref_gray = cv2.cvtColor(ref_rgb, cv2.COLOR_RGB2GRAY)
    cur_gray = cv2.cvtColor(cur_rgb, cv2.COLOR_RGB2GRAY)
    ref_edges = cv2.Canny(ref_gray, 60, 150) > 0
    cur_edges = cv2.Canny(cur_gray, 60, 150) > 0
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    ref_e_dil = cv2.dilate(ref_edges.astype(np.uint8), k) > 0
    cur_e_dil = cv2.dilate(cur_edges.astype(np.uint8), k) > 0
    edge_inter = int(np.sum(ref_edges & cur_e_dil) + np.sum(cur_edges & ref_e_dil))
    edge_total = int(np.sum(ref_edges) + np.sum(cur_edges))
    edge_iou = float(edge_inter / edge_total) if edge_total > 0 else 1.0
    edge_diff = ((ref_edges & ~cur_e_dil) | (cur_edges & ~ref_e_dil)).astype(np.float32)
    edge_diff = cv2.GaussianBlur(edge_diff, (5, 5), 0)

    sil_diff = ((ref_mask > 0) ^ (cur_mask > 0)).astype(np.float32)
    union_f = union.astype(np.float32)

    combined = np.clip(0.55 * sil_diff + 0.30 * (lab_diff * union_f) + 0.25 * (edge_diff * union_f), 0.0, 1.0)
    metrics: Dict[str, Any] = {
        "pixel_mae": round(float(lab_diff[union].mean()) if np.any(union) else 0.0, 4),
        "edge_alignment": round(edge_iou, 4),
    }

    if ref_depth is not None and cur_depth is not None:
        rd = ref_depth.astype(np.float32) / 255.0
        cd = cur_depth.astype(np.float32) / 255.0
        if rd.ndim == 3:
            rd = rd[:, :, 0]
        if cd.ndim == 3:
            cd = cd[:, :, 0]
        depth_diff = np.abs(rd - cd) * union_f
        combined = np.clip(combined * 0.75 + depth_diff * 0.55, 0.0, 1.0)
        metrics["depth_mae"] = round(float(depth_diff[union].mean()) if np.any(union) else 0.0, 4)

    return combined, metrics


def detect_top_k_defects(
    error_map: np.ndarray,
    top_k: int = 3,
    grid_n: int = 10,
    min_error: float = 0.12,
) -> List[Dict[str, Any]]:
    """
    Find up to `top_k` non-overlapping localized defect bounding boxes ranked by error energy.
    Each defect includes pixel bbox, normalized bbox, error score, and calibrated grid cell label.
    """
    if top_k <= 0:
        return []
    h, w = error_map.shape[:2]
    smooth = cv2.GaussianBlur(error_map, (0, 0), sigmaX=max(3.0, min(h, w) / 80.0))
    hot = (smooth >= max(min_error, float(np.percentile(smooth, 92)))).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    hot = cv2.dilate(hot, kernel)

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(hot, connectivity=8)
    candidates: List[Tuple[float, Tuple[int, int, int, int]]] = []
    min_side = max(24, min(h, w) // 10)
    pad = max(12, min(h, w) // 25)

    for lbl in range(1, num_labels):
        x, y, bw, bh, area = stats[lbl]
        if area < 16:
            continue
        score = float(error_map[labels == lbl].sum())
        if score <= 0:
            continue
        # Expand to a square-ish diagnostic crop around the defect centroid
        cx = x + bw // 2
        cy = y + bh // 2
        side = max(bw + 2 * pad, bh + 2 * pad, min_side)
        side = min(side, min(h, w))
        x0 = max(0, min(w - side, cx - side // 2))
        y0 = max(0, min(h - side, cy - side // 2))
        candidates.append((score, (int(x0), int(y0), int(x0 + side), int(y0 + side))))

    candidates.sort(key=lambda item: item[0], reverse=True)
    selected: List[Dict[str, Any]] = []
    for score, box in candidates:
        x0, y0, x1, y1 = box
        # Suppress heavy overlap (>40% IoU) with an already-selected higher-ranked defect
        overlap = False
        for prev in selected:
            px0, py0, px1, py1 = prev["bbox_px"]
            ix0, iy0 = max(x0, px0), max(y0, py0)
            ix1, iy1 = min(x1, px1), min(y1, py1)
            if ix1 > ix0 and iy1 > iy0:
                ia = (ix1 - ix0) * (iy1 - iy0)
                ua = (x1 - x0) * (y1 - y0) + (px1 - px0) * (py1 - py0) - ia
                if ia / max(ua, 1) > 0.4:
                    overlap = True
                    break
        if overlap:
            continue

        cx_norm = ((x0 + x1) * 0.5) / w
        cy_norm = ((y0 + y1) * 0.5) / h
        cell_label = None
        if grid_n > 0:
            gc = min(grid_n - 1, max(0, int(cx_norm * grid_n)))
            gr = min(grid_n - 1, max(0, int(cy_norm * grid_n)))
            cell_label = f"{_col_label(gc)}{gr + 1}"

        selected.append(
            {
                "rank": len(selected) + 1,
                "bbox_px": [x0, y0, x1, y1],
                "bbox_norm": [round(x0 / w, 4), round(y0 / h, 4), round(x1 / w, 4), round(y1 / h, 4)],
                "grid_cell": cell_label,
                "error_energy": round(score, 2),
                "mean_error": round(float(error_map[y0:y1, x0:x1].mean()), 4),
            }
        )
        if len(selected) >= top_k:
            break
    return selected


def draw_calibrated_grid(
    rgb: np.ndarray,
    grid_n: int = 10,
    highlight_cell: Optional[Tuple[int, int]] = None,
) -> np.ndarray:
    """
    Overlay a calibrated square coordinate grid (ZONA Slide 03/04 style) with
    subtle major/center crosshairs, edge cell labels (A..N, 1..N), and optional
    orange target square at `highlight_cell`.
    """
    if grid_n <= 0:
        return rgb.copy()
    pil_img = Image.fromarray(rgb).convert("RGBA")
    overlay = Image.new("RGBA", pil_img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    w, h = pil_img.size
    font = ImageFont.load_default()

    mid_i = grid_n // 2
    for i in range(1, grid_n):
        x = int(round(i * w / grid_n))
        y = int(round(i * h / grid_n))
        is_center = i == mid_i
        color = (255, 200, 140, 150) if is_center else (220, 225, 235, 78)
        width = 2 if is_center else 1
        draw.line([(x, 0), (x, h)], fill=color, width=width)
        draw.line([(0, y), (w, y)], fill=color, width=width)

    # Compact edge indices (A..N top, 1..N left)
    for i in range(grid_n):
        x = int(round((i + 0.5) * w / grid_n)) - 3
        y = int(round((i + 0.5) * h / grid_n)) - 5
        draw.text((x, 3), _col_label(i), fill=(255, 230, 190, 210), font=font)
        draw.text((3, y), str(i + 1), fill=(255, 230, 190, 210), font=font)

    if highlight_cell is not None:
        hc, hr = highlight_cell
        x0 = int(round(hc * w / grid_n))
        y0 = int(round(hr * h / grid_n))
        x1 = int(round((hc + 1) * w / grid_n))
        y1 = int(round((hr + 1) * h / grid_n))
        draw.rectangle([(x0, y0), (x1, y1)], outline=(255, 110, 42, 255), width=3)

    composited = Image.alpha_composite(pil_img, overlay).convert("RGB")
    return np.asarray(composited)


def make_vertical_ruler(height: int, width: int = 28, grid_n: int = 10) -> np.ndarray:
    """Create a dark graduated vertical measurement ruler with orange center '+' crosshair (ZONA Slide 04/04)."""
    img = Image.new("RGB", (width, height), (18, 22, 28))
    draw = ImageDraw.Draw(img)
    cx = width // 2
    draw.line([(cx, 0), (cx, height)], fill=(120, 130, 145), width=1)
    ticks = max(grid_n * 2, 20)
    for i in range(ticks + 1):
        y = int(round(i * (height - 1) / ticks))
        major = (i % 2 == 0)
        half = 7 if major else 4
        draw.line([(cx - half, y), (cx + half, y)], fill=(160, 170, 185) if major else (95, 105, 120), width=1)
    cy = height // 2
    draw.line([(cx - 9, cy), (cx + 9, cy)], fill=(255, 105, 50), width=2)
    draw.line([(cx, cy - 9), (cx, cy + 9)], fill=(255, 105, 50), width=2)
    return np.asarray(img)


def _label_tile(rgb: np.ndarray, title: str, accent: Tuple[int, int, int] = (120, 200, 255)) -> np.ndarray:
    """Prepend a crisp dark header bar onto an RGB numpy tile."""
    h, w = rgb.shape[:2]
    bar_h = 26
    out = np.full((h + bar_h, w, 3), (26, 31, 40), dtype=np.uint8)
    out[bar_h:, :, :] = rgb
    pil = Image.fromarray(out)
    draw = ImageDraw.Draw(pil)
    draw.line([(0, bar_h - 1), (w, bar_h - 1)], fill=(55, 65, 80), width=1)
    draw.text((8, 7), title, fill=accent, font=ImageFont.load_default())
    return np.asarray(pil)


def render_heatmap_overlay(cur_rgb: np.ndarray, error_map: np.ndarray, defects: Sequence[Dict[str, Any]]) -> np.ndarray:
    """Render blended INFERNO error heatmap with numbered boxes around top-K defect zones."""
    heat_u8 = np.clip(error_map * 255.0, 0, 255).astype(np.uint8)
    heat_bgr = cv2.applyColorMap(heat_u8, cv2.COLORMAP_INFERNO)
    heat_rgb = cv2.cvtColor(heat_bgr, cv2.COLOR_BGR2RGB)
    blended = cv2.addWeighted(cur_rgb, 0.35, heat_rgb, 0.65, 0)
    pil = Image.fromarray(blended)
    draw = ImageDraw.Draw(pil)
    font = ImageFont.load_default()
    for d in defects:
        x0, y0, x1, y1 = d["bbox_px"]
        tag = f"#{d['rank']}" + (f" [{d['grid_cell']}]" if d.get("grid_cell") else "")
        draw.rectangle([(x0, y0), (x1, y1)], outline=(80, 255, 160), width=2)
        draw.rectangle([(x0, max(0, y0 - 14)), (min(cur_rgb.shape[1], x0 + 68), y0)], fill=(18, 22, 28))
        draw.text((x0 + 3, max(0, y0 - 12)), tag, fill=(80, 255, 160), font=font)
    return np.asarray(pil)


def analyze_view(
    ref_path: Path,
    render_path: Path,
    out_dir: Path,
    *,
    view_name: str = "view",
    prev_path: Optional[Path] = None,
    ref_depth_path: Optional[Path] = None,
    render_depth_path: Optional[Path] = None,
    grid_n: int = 10,
    highlight_cell_spec: Optional[str] = None,
    top_k: int = 3,
    min_iou: Optional[float] = None,
    bg_tolerance: int = 28,
    panel_size: int = 384,
) -> Dict[str, Any]:
    """Run full silhouette + grid + heatmap + auto-crop analysis on one aligned view."""
    out_dir.mkdir(parents=True, exist_ok=True)
    ref_rgb, ref_alpha = _load_rgba(ref_path)
    cur_rgb, cur_alpha = _load_rgba(render_path)

    # Align render onto reference resolution (preserve aspect via resize to ref WxH)
    ref_h, ref_w = ref_rgb.shape[:2]
    if cur_rgb.shape[:2] != (ref_h, ref_w):
        cur_rgb = _resize_to(cur_rgb, (ref_w, ref_h))
        if cur_alpha is not None:
            cur_alpha = _resize_to(cur_alpha, (ref_w, ref_h), nearest=True)

    prev_rgb = None
    if prev_path is not None:
        prev_rgb, _ = _load_rgba(prev_path)
        if prev_rgb.shape[:2] != (ref_h, ref_w):
            prev_rgb = _resize_to(prev_rgb, (ref_w, ref_h))

    ref_depth = cur_depth = None
    if ref_depth_path is not None and render_depth_path is not None:
        ref_depth, _ = _load_rgba(ref_depth_path)
        cur_depth, _ = _load_rgba(render_depth_path)
        if ref_depth.shape[:2] != (ref_h, ref_w):
            ref_depth = _resize_to(ref_depth, (ref_w, ref_h))
        if cur_depth.shape[:2] != (ref_h, ref_w):
            cur_depth = _resize_to(cur_depth, (ref_w, ref_h))

    highlight = parse_grid_cell(highlight_cell_spec, grid_n)
    ref_mask = extract_silhouette_mask(ref_rgb, ref_alpha, bg_tolerance=bg_tolerance)
    cur_mask = extract_silhouette_mask(cur_rgb, cur_alpha, bg_tolerance=bg_tolerance)

    sil_metrics = compute_silhouette_metrics(ref_mask, cur_mask)
    error_map, diff_metrics = compute_diff_map(ref_rgb, cur_rgb, ref_mask, cur_mask, ref_depth, cur_depth)
    defects = detect_top_k_defects(error_map, top_k=top_k, grid_n=grid_n)

    # Compose 1 compact diagnostic dashboard image
    scale = panel_size / max(ref_h, ref_w)
    pw, ph = max(64, int(round(ref_w * scale))), max(64, int(round(ref_h * scale)))

    ref_grid = draw_calibrated_grid(_resize_to(ref_rgb, (pw, ph)), grid_n=grid_n, highlight_cell=highlight)
    cur_grid = draw_calibrated_grid(_resize_to(cur_rgb, (pw, ph)), grid_n=grid_n, highlight_cell=highlight)
    sil_vis = _resize_to(render_silhouette_delta(ref_mask, cur_mask), (pw, ph), nearest=True)
    heat_vis = _resize_to(render_heatmap_overlay(cur_rgb, error_map, defects), (pw, ph))

    tile_ref = _label_tile(ref_grid, f"[REF] {view_name} (grid {grid_n}x{grid_n})", (110, 230, 150))
    tile_cur = _label_tile(cur_grid, f"[3D] {view_name}", (110, 190, 255))
    ruler = make_vertical_ruler(tile_ref.shape[0], width=26, grid_n=grid_n)
    tile_sil = _label_tile(
        sil_vis,
        f"[SILHOUETTE] IoU={sil_metrics['silhouette_iou']:.3f} (+R/-B)",
        (255, 190, 110),
    )
    tile_heat = _label_tile(heat_vis, f"[HEATMAP] MAE={diff_metrics['pixel_mae']:.3f}", (255, 130, 130))

    top_row = np.concatenate([tile_ref, ruler, tile_cur, tile_sil, tile_heat], axis=1)

    # Bottom row: auto-cropped top-K defects (Ref | Prev? | Curr | Heat)
    crop_rows: List[np.ndarray] = []
    crop_side = max(120, min(180, ph // 2))
    for d in defects:
        x0, y0, x1, y1 = d["bbox_px"]
        c_ref = _resize_to(ref_rgb[y0:y1, x0:x1], (crop_side, crop_side))
        c_cur = _resize_to(cur_rgb[y0:y1, x0:x1], (crop_side, crop_side))
        c_heat_u8 = np.clip(error_map[y0:y1, x0:x1] * 255.0, 0, 255).astype(np.uint8)
        c_heat = _resize_to(cv2.cvtColor(cv2.applyColorMap(c_heat_u8, cv2.COLORMAP_INFERNO), cv2.COLOR_BGR2RGB), (crop_side, crop_side))
        tag = f"#{d['rank']} [{d['grid_cell']}]" if d.get("grid_cell") else f"#{d['rank']}"
        parts = [_label_tile(c_ref, f"{tag} Ref", (110, 230, 150))]
        if prev_rgb is not None:
            c_prev = _resize_to(prev_rgb[y0:y1, x0:x1], (crop_side, crop_side))
            parts.append(_label_tile(c_prev, f"{tag} Prev", (210, 200, 120)))
        parts.append(_label_tile(c_cur, f"{tag} Curr", (110, 190, 255)))
        parts.append(_label_tile(c_heat, f"{tag} Diff", (255, 130, 130)))
        crop_rows.append(np.concatenate(parts, axis=1))

    if crop_rows:
        pad_gap = np.full((crop_rows[0].shape[0], 12, 3), (18, 22, 28), dtype=np.uint8)
        strip_items: List[np.ndarray] = []
        for idx, cr in enumerate(crop_rows):
            if idx > 0:
                strip_items.append(pad_gap)
            strip_items.append(cr)
        bottom = np.concatenate(strip_items, axis=1)
        if bottom.shape[1] > top_row.shape[1]:
            scale_b = top_row.shape[1] / bottom.shape[1]
            bottom = _resize_to(bottom, (top_row.shape[1], max(64, int(round(bottom.shape[0] * scale_b)))))
        elif bottom.shape[1] < top_row.shape[1]:
            pad_r = np.full((bottom.shape[0], top_row.shape[1] - bottom.shape[1], 3), (18, 22, 28), dtype=np.uint8)
            bottom = np.concatenate([bottom, pad_r], axis=1)
        sep = np.full((6, top_row.shape[1], 3), (42, 50, 64), dtype=np.uint8)
        dashboard = np.concatenate([top_row, sep, bottom], axis=0)
    else:
        dashboard = top_row

    diag_path = out_dir / f"{view_name}_diagnostic.png"
    Image.fromarray(dashboard).save(diag_path, "PNG")

    passed = True
    if min_iou is not None and sil_metrics["silhouette_iou"] < min_iou:
        passed = False

    report: Dict[str, Any] = {
        "view": view_name,
        "passed": passed,
        "ref_path": str(ref_path),
        "render_path": str(render_path),
        "diagnostic_path": str(diag_path),
        "grid_n": grid_n,
        "highlight_cell": highlight_cell_spec,
        "metrics": {**sil_metrics, **diff_metrics},
        "defect_crops": defects,
    }
    metrics_path = out_dir / f"{view_name}_metrics.json"
    metrics_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def evaluate_round(
    views: Sequence[Tuple[str, Path, Path, Optional[Path]]],
    out_dir: Path,
    *,
    round_id: str = "round_01",
    prev_ledger_path: Optional[Path] = None,
    camera_meta: Optional[Dict[str, Any]] = None,
    grid_n: int = 10,
    top_k: int = 2,
    min_iou: Optional[float] = None,
    max_regression: float = 0.015,
    is_holdout: bool = False,
    bg_tolerance: int = 28,
) -> Dict[str, Any]:
    """
    Evaluate multiple views in one round, emit a single combined multi-angle contact sheet,
    enforce fixed-camera lock against the prior ledger, and flag any per-angle IoU regression.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    prev_ledger = None
    if prev_ledger_path is not None and prev_ledger_path.is_file():
        prev_ledger = json.loads(prev_ledger_path.read_text(encoding="utf-8"))

    camera_lock_ok = True
    camera_lock_diff: List[str] = []
    if prev_ledger is not None and camera_meta is not None and prev_ledger.get("camera_meta"):
        prev_cam = prev_ledger["camera_meta"]
        if prev_cam != camera_meta:
            camera_lock_ok = False
            all_keys = sorted(set(prev_cam.keys()) | set(camera_meta.keys()))
            for k in all_keys:
                if prev_cam.get(k) != camera_meta.get(k):
                    camera_lock_diff.append(f"camera_meta.{k} changed: {prev_cam.get(k)!r} -> {camera_meta.get(k)!r}")

    view_reports: List[Dict[str, Any]] = []
    tiles: List[np.ndarray] = []
    for name, ref_p, ren_p, prev_p in views:
        rep = analyze_view(
            ref_p,
            ren_p,
            out_dir / "views",
            view_name=name,
            prev_path=prev_p,
            grid_n=grid_n,
            top_k=top_k,
            min_iou=min_iou,
            bg_tolerance=bg_tolerance,
            panel_size=280,
        )
        view_reports.append(rep)
        img = np.asarray(Image.open(rep["diagnostic_path"]).convert("RGB"))
        tiles.append(img)

    # Stack view dashboards vertically into 1 combined multi-angle sheet (token-efficient)
    max_w = max(t.shape[1] for t in tiles)
    rows: List[np.ndarray] = []
    for idx, t in enumerate(tiles):
        if t.shape[1] < max_w:
            pad = np.full((t.shape[0], max_w - t.shape[1], 3), (18, 22, 28), dtype=np.uint8)
            t = np.concatenate([t, pad], axis=1)
        if idx > 0:
            rows.append(np.full((8, max_w, 3), (48, 56, 72), dtype=np.uint8))
        rows.append(t)
    composite_path = out_dir / f"{round_id}_composite.png"
    Image.fromarray(np.concatenate(rows, axis=0)).save(composite_path, "PNG")

    ious = [r["metrics"]["silhouette_iou"] for r in view_reports]
    mean_iou = round(float(np.mean(ious)), 4) if ious else 0.0
    min_view_iou = round(float(np.min(ious)), 4) if ious else 0.0

    regressed_views: List[Dict[str, Any]] = []
    delta_mean_iou: Optional[float] = None
    if prev_ledger is not None:
        prev_by_name = {v["view"]: v["metrics"]["silhouette_iou"] for v in prev_ledger.get("views", [])}
        delta_mean_iou = round(mean_iou - float(prev_ledger.get("mean_silhouette_iou", mean_iou)), 4)
        for rep in view_reports:
            vname = rep["view"]
            if vname in prev_by_name:
                delta = round(rep["metrics"]["silhouette_iou"] - float(prev_by_name[vname]), 4)
                rep["iou_delta_vs_prev"] = delta
                if delta < -max_regression:
                    regressed_views.append(
                        {
                            "view": vname,
                            "prev_iou": prev_by_name[vname],
                            "curr_iou": rep["metrics"]["silhouette_iou"],
                            "delta": delta,
                        }
                    )

    all_views_pass = all(r["passed"] for r in view_reports)
    passed = bool(all_views_pass and camera_lock_ok and not regressed_views)

    ledger: Dict[str, Any] = {
        "round_id": round_id,
        "is_holdout": is_holdout,
        "passed": passed,
        "mean_silhouette_iou": mean_iou,
        "min_silhouette_iou": min_view_iou,
        "delta_mean_iou": delta_mean_iou,
        "camera_lock_ok": camera_lock_ok,
        "camera_lock_diff": camera_lock_diff,
        "camera_meta": camera_meta,
        "regressed_views": regressed_views,
        "composite_path": str(composite_path),
        "views": view_reports,
    }
    ledger_path = out_dir / f"{round_id}_ledger.json"
    ledger_path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")
    return ledger


def _parse_view_arg(spec: str) -> Tuple[str, Path, Path, Optional[Path]]:
    """Parse 'name=ref_path:render_path[:prev_path]' safely even with Windows drive letters."""
    if "=" not in spec:
        raise ValueError(f"Expected view spec 'name=ref|render[|prev]', got {spec!r}")
    name, rest = spec.split("=", 1)
    sep = "|" if "|" in rest else ";"
    parts = [p.strip() for p in rest.split(sep) if p.strip()]
    if len(parts) not in (2, 3):
        raise ValueError(f"View {name!r} must have 2 or 3 paths separated by '|' (ref|render[|prev])")
    prev_p = Path(parts[2]) if len(parts) == 3 else None
    return name.strip(), Path(parts[0]), Path(parts[1]), prev_p


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="OpenCV + Concept-Grid 3D Visual Diagnostic Ruler (Silhouette IoU, Heatmaps, Auto-Crops, Regression Guard)"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_an = sub.add_parser("analyze", help="Analyze a single aligned reference vs 3D render pair")
    p_an.add_argument("--ref", type=Path, required=True, help="Ground-truth concept / reference image")
    p_an.add_argument("--render", type=Path, required=True, help="Current 3D render image")
    p_an.add_argument("--prev", type=Path, default=None, help="Optional previous round render for Before/After zoom")
    p_an.add_argument("--ref-depth", type=Path, default=None, help="Optional reference depth map")
    p_an.add_argument("--render-depth", type=Path, default=None, help="Optional render depth map")
    p_an.add_argument("--out-dir", type=Path, required=True, help="Output directory for diagnostic sheet and JSON")
    p_an.add_argument("--view-name", default="view", help="View label (e.g. front, side, face_045)")
    p_an.add_argument("--grid", type=int, default=10, help="Calibrated NxN concept grid density (0 disables)")
    p_an.add_argument("--highlight-cell", default=None, help="Optional orange target cell e.g. 'C6' or '2,5'")
    p_an.add_argument("--top-k", type=int, default=3, help="Number of auto-cropped localized defect zones")
    p_an.add_argument("--min-iou", type=float, default=None, help="Optional minimum silhouette IoU to pass")
    p_an.add_argument("--bg-tolerance", type=int, default=28, help="Background Lab distance tolerance")

    p_rd = sub.add_parser("round", help="Evaluate multiple views with regression guard and fixed-camera lock")
    p_rd.add_argument("--view", action="append", default=[], help="Repeatable 'name=ref|render[|prev]'")
    p_rd.add_argument("--spec", type=Path, default=None, help="Optional JSON spec with views & camera_meta")
    p_rd.add_argument("--out-dir", type=Path, required=True, help="Output directory for round composite and ledger")
    p_rd.add_argument("--round-id", default="round_01", help="Round identifier (e.g. round_02, holdout_final)")
    p_rd.add_argument("--prev-ledger", type=Path, default=None, help="Prior round ledger JSON for regression/camera checks")
    p_rd.add_argument("--camera-meta", type=Path, default=None, help="Locked camera metadata JSON")
    p_rd.add_argument("--grid", type=int, default=10, help="Calibrated NxN grid density")
    p_rd.add_argument("--top-k", type=int, default=2, help="Auto-cropped defects per view")
    p_rd.add_argument("--min-iou", type=float, default=None, help="Optional minimum silhouette IoU per view")
    p_rd.add_argument("--max-regression", type=float, default=0.015, help="Max allowed IoU drop on any angle vs previous round")
    p_rd.add_argument("--holdout", action="store_true", help="Mark this round as a final unseen holdout verification pass")
    p_rd.add_argument("--bg-tolerance", type=int, default=28, help="Background Lab distance tolerance")

    args = parser.parse_args(argv)

    if args.cmd == "analyze":
        report = analyze_view(
            args.ref,
            args.render,
            args.out_dir,
            view_name=args.view_name,
            prev_path=args.prev,
            ref_depth_path=args.ref_depth,
            render_depth_path=args.render_depth,
            grid_n=args.grid,
            highlight_cell_spec=args.highlight_cell,
            top_k=args.top_k,
            min_iou=args.min_iou,
            bg_tolerance=args.bg_tolerance,
        )
        print(json.dumps(report, indent=2))
        return 0 if report["passed"] else 1

    views: List[Tuple[str, Path, Path, Optional[Path]]] = [_parse_view_arg(v) for v in args.view]
    camera_meta: Optional[Dict[str, Any]] = None
    if args.spec is not None:
        spec_data = json.loads(args.spec.read_text(encoding="utf-8"))
        for entry in spec_data.get("views", []):
            views.append(
                (
                    entry["name"],
                    Path(entry["ref"]),
                    Path(entry["render"]),
                    Path(entry["prev"]) if entry.get("prev") else None,
                )
            )
        if spec_data.get("camera_meta"):
            camera_meta = spec_data["camera_meta"]
    if args.camera_meta is not None:
        camera_meta = json.loads(args.camera_meta.read_text(encoding="utf-8"))
    if not views:
        parser.error("Provide at least one --view 'name=ref|render' or --spec <file.json>")

    ledger = evaluate_round(
        views,
        args.out_dir,
        round_id=args.round_id,
        prev_ledger_path=args.prev_ledger,
        camera_meta=camera_meta,
        grid_n=args.grid,
        top_k=args.top_k,
        min_iou=args.min_iou,
        max_regression=args.max_regression,
        is_holdout=args.holdout,
        bg_tolerance=args.bg_tolerance,
    )
    print(json.dumps(ledger, indent=2))
    return 0 if ledger["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
