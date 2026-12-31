#!/usr/bin/env python3
"""
optimize_gltf_assets.py - Build-Side glTF/GLB Compression & Delivery Budget Gate

Compresses exported .glb/.gltf assets for browser and engine delivery using
gltf-transform (Meshopt / Draco + KTX2 / WebP) or gltfpack, audits raw vs.
compressed sizes, and enforces a total delivery size budget (e.g. <= 120 MB).

Zero third-party Python dependencies (pure stdlib). External CLI tools
(gltf-transform, gltfpack, or npx @gltf-transform/cli) are auto-detected.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


GLTF_EXTENSIONS = (".glb", ".gltf")


def inspect_glb_summary(filepath: Path) -> Dict[str, Any]:
    """Read glTF 2.0 header and JSON chunk metadata without external deps."""
    size_bytes = filepath.stat().st_size if filepath.exists() else 0
    info: Dict[str, Any] = {
        "file": str(filepath),
        "name": filepath.name,
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / (1024 * 1024), 4),
        "extensions_used": [],
        "mesh_count": 0,
        "image_count": 0,
        "has_mesh_compression": False,
        "has_ktx2_textures": False,
    }
    if not filepath.exists():
        info["error"] = "file_not_found"
        return info

    json_data: Optional[Dict[str, Any]] = None
    try:
        if filepath.suffix.lower() == ".gltf":
            json_data = json.loads(filepath.read_text(encoding="utf-8"))
        elif size_bytes >= 20:
            with filepath.open("rb") as f:
                magic, _ver, _total = struct.unpack("<4sII", f.read(12))
                if magic != b"glTF":
                    info["error"] = "invalid_glb_magic"
                    return info
                chunk_len, chunk_type = struct.unpack("<I4s", f.read(8))
                if chunk_type == b"JSON":
                    json_data = json.loads(f.read(chunk_len).decode("utf-8").strip())
    except Exception as exc:
        info["error"] = f"parse_error: {exc}"
        return info

    if isinstance(json_data, dict):
        exts = list(json_data.get("extensionsUsed", []))
        info["extensions_used"] = exts
        info["mesh_count"] = len(json_data.get("meshes", []))
        info["image_count"] = len(json_data.get("images", []))
        info["has_mesh_compression"] = any(
            e in exts
            for e in (
                "KHR_draco_mesh_compression",
                "EXT_meshopt_compression",
                "KHR_meshopt_compression",
            )
        )
        info["has_ktx2_textures"] = "KHR_texture_basisu" in exts
    return info


def detect_compressor(preferred: str = "auto") -> Tuple[Optional[str], List[str]]:
    """Detect available glTF compression CLI backend."""
    candidates: List[Tuple[str, List[str]]] = []
    if preferred in ("auto", "gltf-transform"):
        gt = shutil.which("gltf-transform")
        if gt:
            candidates.append(("gltf-transform", [gt]))
    if preferred in ("auto", "gltfpack"):
        gp = shutil.which("gltfpack")
        if gp:
            candidates.append(("gltfpack", [gp]))
    if preferred in ("auto", "gltf-transform", "npx"):
        npx = shutil.which("npx")
        if npx:
            candidates.append(("gltf-transform-npx", [npx, "-y", "@gltf-transform/cli"]))

    if candidates:
        return candidates[0]
    return None, []


def build_compression_command(
    backend_name: str,
    backend_cmd: List[str],
    src: Path,
    dst: Path,
    mesh_codec: str = "meshopt",
    texture_codec: str = "ktx2",
    max_texture_size: int = 1024,
    simplify_ratio: Optional[float] = None,
) -> List[str]:
    """Construct the exact CLI command to optimize one glTF/GLB asset."""
    if backend_name == "gltfpack":
        cmd = list(backend_cmd) + ["-i", str(src), "-o", str(dst)]
        if mesh_codec in ("meshopt", "draco"):
            cmd.append("-cc")
        if texture_codec == "ktx2":
            cmd.append("-tc")
        if simplify_ratio is not None and 0.05 <= simplify_ratio < 1.0:
            cmd.extend(["-si", f"{simplify_ratio:.3f}"])
        return cmd

    # gltf-transform optimize pipeline
    cmd = list(backend_cmd) + [
        "optimize",
        str(src),
        str(dst),
        "--compress",
        mesh_codec,
        "--texture-size",
        str(max_texture_size),
    ]
    if texture_codec == "ktx2":
        cmd.extend(["--texture-compress", "ktx2"])
    elif texture_codec in ("webp", "avif", "auto"):
        cmd.extend(["--texture-compress", texture_codec])
    else:
        cmd.extend(["--texture-compress", "false"])

    if simplify_ratio is not None and 0.05 <= simplify_ratio < 1.0:
        cmd.extend(["--simplify", "true", "--simplify-ratio", f"{simplify_ratio:.3f}"])
    else:
        cmd.extend(["--simplify", "false"])
    return cmd


def collect_gltf_files(target: Path) -> List[Path]:
    """Collect .glb and .gltf files from a file or directory recursively."""
    if target.is_file():
        return [target] if target.suffix.lower() in GLTF_EXTENSIONS else []
    if not target.exists():
        return []
    return sorted(
        p for p in target.rglob("*") if p.is_file() and p.suffix.lower() in GLTF_EXTENSIONS
    )


def optimize_assets(
    input_path: Path,
    output_dir: Optional[Path] = None,
    backend: str = "auto",
    mesh_codec: str = "meshopt",
    texture_codec: str = "ktx2",
    max_texture_size: int = 1024,
    simplify_ratio: Optional[float] = None,
    budget_mb: Optional[float] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Audit and optionally compress all glTF/GLB assets under input_path."""
    files = collect_gltf_files(input_path)
    if not files:
        return {
            "status": "FAIL",
            "passed": False,
            "error": f"No .glb or .gltf files found at {input_path}",
            "files": [],
        }

    backend_name, backend_cmd = detect_compressor(backend)
    if not dry_run and not backend_name:
        return {
            "status": "FAIL",
            "passed": False,
            "error": (
                "No glTF compression tool found (tried gltf-transform, gltfpack, npx). "
                "Install with `npm i -g @gltf-transform/cli` or pass --dry-run to audit sizes."
            ),
            "files": [],
        }

    base_root = input_path.parent if input_path.is_file() else input_path
    out_root = output_dir if output_dir else (base_root / "optimized")
    if not dry_run:
        out_root.mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []
    total_before = 0
    total_after = 0
    failures: List[str] = []

    for src in files:
        before = inspect_glb_summary(src)
        total_before += before["size_bytes"]
        rel = src.relative_to(base_root)
        dst = (out_root / rel).with_suffix(".glb")

        plan_backend = backend_name or "gltf-transform"
        plan_cmd_prefix = backend_cmd or ["gltf-transform"]
        cmd = build_compression_command(
            backend_name=plan_backend,
            backend_cmd=plan_cmd_prefix,
            src=src,
            dst=dst,
            mesh_codec=mesh_codec,
            texture_codec=texture_codec,
            max_texture_size=max_texture_size,
            simplify_ratio=simplify_ratio,
        )

        entry: Dict[str, Any] = {
            "source": str(src),
            "output": str(dst),
            "before": before,
            "command": cmd,
            "status": "DRY_RUN" if dry_run else "PENDING",
        }

        if dry_run:
            total_after += before["size_bytes"]
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if proc.returncode != 0 or not dst.exists():
                entry["status"] = "FAIL"
                entry["stderr"] = (proc.stderr or proc.stdout or "").strip()[-500:]
                failures.append(f"{src.name}: compression failed (rc={proc.returncode})")
                total_after += before["size_bytes"]
            else:
                after = inspect_glb_summary(dst)
                total_after += after["size_bytes"]
                reduction_pct = (
                    round((1.0 - (after["size_bytes"] / before["size_bytes"])) * 100.0, 2)
                    if before["size_bytes"] > 0
                    else 0.0
                )
                entry["after"] = after
                entry["reduction_pct"] = reduction_pct
                entry["status"] = "PASS"

        results.append(entry)

    total_before_mb = round(total_before / (1024 * 1024), 4)
    total_after_mb = round(total_after / (1024 * 1024), 4)
    total_reduction_pct = (
        round((1.0 - (total_after / total_before)) * 100.0, 2) if total_before > 0 else 0.0
    )

    budget_exceeded = budget_mb is not None and total_after_mb > budget_mb
    if budget_exceeded:
        failures.append(
            f"Bundle size {total_after_mb:.2f} MB exceeds delivery budget {budget_mb:.2f} MB"
        )

    passed = len(failures) == 0
    return {
        "status": "PASS" if passed else "FAIL",
        "passed": passed,
        "dry_run": dry_run,
        "backend": backend_name or "none",
        "mesh_codec": mesh_codec,
        "texture_codec": texture_codec,
        "max_texture_size": max_texture_size,
        "file_count": len(results),
        "total_before_bytes": total_before,
        "total_after_bytes": total_after,
        "total_before_mb": total_before_mb,
        "total_after_mb": total_after_mb,
        "total_reduction_pct": total_reduction_pct,
        "budget_mb": budget_mb,
        "budget_exceeded": budget_exceeded,
        "failures": failures,
        "files": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compress glTF/GLB assets (Meshopt/Draco + KTX2) and enforce delivery size budgets."
    )
    parser.add_argument("input", help="Path to a .glb/.gltf file or directory")
    parser.add_argument("--out", default=None, help="Output directory for compressed .glb files")
    parser.add_argument(
        "--backend",
        choices=["auto", "gltf-transform", "gltfpack", "npx"],
        default="auto",
        help="Compression CLI backend (default: auto)",
    )
    parser.add_argument(
        "--mesh-codec",
        choices=["meshopt", "draco"],
        default="meshopt",
        help="Mesh compression codec (default: meshopt)",
    )
    parser.add_argument(
        "--texture-codec",
        choices=["ktx2", "webp", "avif", "auto", "none"],
        default="ktx2",
        help="Texture compression codec (default: ktx2)",
    )
    parser.add_argument(
        "--max-texture-size",
        type=int,
        default=1024,
        help="Maximum texture resolution in pixels (default: 1024)",
    )
    parser.add_argument(
        "--simplify-ratio",
        type=float,
        default=None,
        help="Optional mesh simplification ratio (0.05..0.99)",
    )
    parser.add_argument(
        "--budget-mb",
        type=float,
        default=None,
        help="Fail if total output bundle exceeds this size in MB (e.g. 120)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Audit sizes and print compression plan without modifying files",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    report = optimize_assets(
        input_path=Path(args.input),
        output_dir=Path(args.out) if args.out else None,
        backend=args.backend,
        mesh_codec=args.mesh_codec,
        texture_codec=args.texture_codec,
        max_texture_size=args.max_texture_size,
        simplify_ratio=args.simplify_ratio,
        budget_mb=args.budget_mb,
        dry_run=args.dry_run,
    )
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
