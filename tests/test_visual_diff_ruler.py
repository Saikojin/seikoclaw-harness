"""Behavioral tests for scripts/visual_diff_ruler.py and gridded SxS in scripts/fetch_asset_references.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[1]
RULER_CLI = REPO_ROOT / "scripts" / "visual_diff_ruler.py"
FETCH_CLI = REPO_ROOT / "scripts" / "fetch_asset_references.py"


def _make_head_silhouette(
    path: Path,
    *,
    rgba: bool = False,
    nose_offset_x: int = 0,
    back_dent_x: int = 0,
    size: int = 256,
) -> Path:
    """Create a deterministic stylized profile silhouette (dark backdrop or transparent alpha)."""
    mode = "RGBA" if rgba else "RGB"
    bg = (0, 0, 0, 0) if rgba else (18, 20, 26)
    fill = (210, 155, 120, 255) if rgba else (210, 155, 120)
    img = Image.new(mode, (size, size), bg)
    draw = ImageDraw.Draw(img)
    # Cranium ellipse
    draw.ellipse([70, 48, 196 - back_dent_x, 196], fill=fill)
    # Jaw/chin
    draw.polygon([(78, 140), (140, 212), (166, 175), (105, 120)], fill=fill)
    # Nose protrusion on left side (around column C, row 5-6 in a 10x10 grid)
    draw.polygon(
        [
            (72, 108),
            (46 + nose_offset_x, 128),
            (74, 142),
        ],
        fill=fill,
    )
    img.save(path, "PNG")
    return path


class TestVisualDiffRuler:
    def test_identical_images_achieve_perfect_iou(self, tmp_path):
        ref = _make_head_silhouette(tmp_path / "ref.png", rgba=False)
        ren = _make_head_silhouette(tmp_path / "ren.png", rgba=True)

        proc = subprocess.run(
            [
                sys.executable,
                str(RULER_CLI),
                "analyze",
                "--ref",
                str(ref),
                "--render",
                str(ren),
                "--view-name",
                "face_090",
                "--grid",
                "10",
                "--highlight-cell",
                "C5",
                "--min-iou",
                "0.95",
                "--out-dir",
                str(tmp_path / "out"),
            ],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        report = json.loads(proc.stdout)
        assert report["passed"] is True
        assert report["metrics"]["silhouette_iou"] >= 0.96
        assert report["metrics"]["excess_ratio"] <= 0.02
        assert report["metrics"]["missing_ratio"] <= 0.02
        assert Path(report["diagnostic_path"]).is_file()
        assert (tmp_path / "out" / "face_090_metrics.json").is_file()

    def test_shifted_nose_detects_localized_defect_and_grid_cell(self, tmp_path):
        ref = _make_head_silhouette(tmp_path / "ref.png", nose_offset_x=0)
        early = _make_head_silhouette(tmp_path / "early.png", nose_offset_x=22, back_dent_x=24)

        proc = subprocess.run(
            [
                sys.executable,
                str(RULER_CLI),
                "analyze",
                "--ref",
                str(ref),
                "--render",
                str(early),
                "--view-name",
                "face_090",
                "--grid",
                "10",
                "--highlight-cell",
                "C6",
                "--top-k",
                "2",
                "--min-iou",
                "0.95",
                "--out-dir",
                str(tmp_path / "out"),
            ],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 1
        report = json.loads(proc.stdout)
        assert report["passed"] is False
        assert report["metrics"]["silhouette_iou"] < 0.95
        assert report["metrics"]["missing_ratio"] > 0.05
        assert len(report["defect_crops"]) >= 1
        assert report["defect_crops"][0]["grid_cell"] is not None
        diag = Image.open(report["diagnostic_path"])
        assert diag.width > 800 and diag.height > 300

    def test_round_detects_multi_angle_regression_and_camera_cheat(self, tmp_path):
        ref_f = _make_head_silhouette(tmp_path / "ref_front.png")
        ref_b = _make_head_silhouette(tmp_path / "ref_back.png")
        r1_f = _make_head_silhouette(tmp_path / "r1_front.png", nose_offset_x=14)
        r1_b = _make_head_silhouette(tmp_path / "r1_back.png", back_dent_x=0)

        cam_lock = tmp_path / "cam_lock.json"
        cam_lock.write_text(json.dumps({"lens_mm": 65.0, "resolution": [256, 256]}), encoding="utf-8")

        # Round 1 baseline
        p1 = subprocess.run(
            [
                sys.executable,
                str(RULER_CLI),
                "round",
                "--view",
                f"front={ref_f}|{r1_f}",
                "--view",
                f"back={ref_b}|{r1_b}",
                "--camera-meta",
                str(cam_lock),
                "--round-id",
                "round_01",
                "--out-dir",
                str(tmp_path / "r1"),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        l1 = json.loads(p1.stdout)
        assert l1["passed"] is True
        assert l1["camera_lock_ok"] is True
        assert Path(l1["composite_path"]).is_file()

        # Round 2 improves front, but caves in back -> regression guard MUST fail
        r2_f = _make_head_silhouette(tmp_path / "r2_front.png", nose_offset_x=2)
        r2_b = _make_head_silhouette(tmp_path / "r2_back.png", back_dent_x=28)
        p2 = subprocess.run(
            [
                sys.executable,
                str(RULER_CLI),
                "round",
                "--view",
                f"front={ref_f}|{r2_f}|{r1_f}",
                "--view",
                f"back={ref_b}|{r2_b}|{r1_b}",
                "--camera-meta",
                str(cam_lock),
                "--prev-ledger",
                str(tmp_path / "r1" / "round_01_ledger.json"),
                "--round-id",
                "round_02",
                "--out-dir",
                str(tmp_path / "r2"),
            ],
            capture_output=True,
            text=True,
        )
        assert p2.returncode == 1
        l2 = json.loads(p2.stdout)
        assert l2["passed"] is False
        assert l2["camera_lock_ok"] is True
        assert any(r["view"] == "back" for r in l2["regressed_views"])

        # Round 3 cheats by altering camera focal length -> camera lock MUST fail
        cam_cheat = tmp_path / "cam_cheat.json"
        cam_cheat.write_text(json.dumps({"lens_mm": 85.0, "resolution": [256, 256]}), encoding="utf-8")
        p3 = subprocess.run(
            [
                sys.executable,
                str(RULER_CLI),
                "round",
                "--view",
                f"front={ref_f}|{r2_f}",
                "--view",
                f"back={ref_b}|{r1_b}",
                "--camera-meta",
                str(cam_cheat),
                "--prev-ledger",
                str(tmp_path / "r1" / "round_01_ledger.json"),
                "--round-id",
                "round_03_holdout",
                "--holdout",
                "--out-dir",
                str(tmp_path / "r3"),
            ],
            capture_output=True,
            text=True,
        )
        assert p3.returncode == 1
        l3 = json.loads(p3.stdout)
        assert l3["passed"] is False
        assert l3["camera_lock_ok"] is False
        assert l3["is_holdout"] is True
        assert any("lens_mm" in d for d in l3["camera_lock_diff"])


class TestGriddedSxsComposite:
    def test_fetch_composite_with_grid_and_ruler(self, tmp_path):
        ref = _make_head_silhouette(tmp_path / "ref.png")
        cap = _make_head_silhouette(tmp_path / "cap.png", nose_offset_x=10)
        out = tmp_path / "sxs_gridded.png"

        proc = subprocess.run(
            [
                sys.executable,
                str(FETCH_CLI),
                "composite",
                "--ref",
                str(ref),
                "--capture",
                str(cap),
                "--grid",
                "10",
                "--ruler",
                "--highlight-cell",
                "C6",
                "--output",
                str(out),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        res = json.loads(proc.stdout)
        assert res["status"] == "PASS"
        im = Image.open(out)
        # Ruler adds 28px between two 600px square scaled panels (600 + 28 + 600 = 1228)
        assert im.width == 1228
        assert im.height == 660
