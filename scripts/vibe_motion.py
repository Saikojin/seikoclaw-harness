#!/usr/bin/env python3
"""
vibe_motion.py - SeikoClaw CLI wrapper for the vendored 3AGameFactory-Motion
(`vibe_motion_utils`) deterministic parametric rigging & motion engine.

Runs 100% offline on CPU (Python + NumPy + SciPy) to compile compact JSON
skeleton/rigging/motion configs into BVH clips, animated GLBs, and structured
QA reports (`vibe_report.json`, `skin_report.json`, `rig_report.json`).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
SIDECAR_DIR = REPO_ROOT / "sidecars" / "vibe-motion"
EXAMPLES_DIR = SIDECAR_DIR / "examples"

if str(SIDECAR_DIR) not in sys.path:
    sys.path.insert(0, str(SIDECAR_DIR))


def list_examples() -> list[str]:
    if not EXAMPLES_DIR.is_dir():
        return []
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def run_vibe_motion(
    config: Dict[str, Any],
    out_dir: Path,
    task_id: str = "motion",
    mesh_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Execute deterministic vibe-motion generation and write artifacts to `out_dir`."""
    from vibe_motion_utils.pipeline import generate_vibe_motion

    mesh = None
    if mesh_path is not None:
        from vibe_motion_utils.rigging_utils.mesh import CreatureMesh
        mesh = CreatureMesh.load(str(mesh_path))

    artifacts = generate_vibe_motion(config=config, mesh=mesh)
    out_dir.mkdir(parents=True, exist_ok=True)

    bvh_path = out_dir / f"{task_id}.bvh"
    bvh_path.write_bytes(artifacts["bvh_bytes"])

    report_path = out_dir / "vibe_report.json"
    report_path.write_text(artifacts["vibe_report_json"], encoding="utf-8")

    outputs: Dict[str, Any] = {
        "task_id": task_id,
        "action": artifacts["action"],
        "fps": artifacts["fps"],
        "frames": artifacts["frames"],
        "bvh_path": str(bvh_path),
        "vibe_report_path": str(report_path),
        "failures": list(artifacts["metrics"].get("failures", [])),
        "warnings": list(artifacts.get("warnings", [])),
    }

    if "animated_glb_bytes" in artifacts:
        glb_path = out_dir / f"{task_id}.glb"
        glb_path.write_bytes(artifacts["animated_glb_bytes"])
        outputs["animated_glb_path"] = str(glb_path)

    if "skin_report_json" in artifacts:
        skin_report_path = out_dir / "skin_report.json"
        skin_report_path.write_text(artifacts["skin_report_json"], encoding="utf-8")
        outputs["skin_report_path"] = str(skin_report_path)

    if "rig_report_json" in artifacts:
        rig_report_path = out_dir / "rig_report.json"
        rig_report_path.write_text(artifacts["rig_report_json"], encoding="utf-8")
        outputs["rig_report_path"] = str(rig_report_path)

    outputs["passed"] = len(outputs["failures"]) == 0
    return outputs


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic CPU rigging & parametric motion generator (3AGameFactory-Motion / vibe-motion)"
    )
    parser.add_argument("--config", type=Path, default=None, help="Path to motion/rigging JSON config")
    parser.add_argument("--example", type=str, default=None, help="Run a bundled example by stem name (e.g. male02_landing)")
    parser.add_argument("--list-examples", action="store_true", help="List bundled example configs and exit")
    parser.add_argument("--mesh", type=Path, default=None, help="Optional target .glb/.obj mesh for rigging, skinning, and animated GLB export")
    parser.add_argument("--out-dir", type=Path, default=Path("artifacts/vibe-motion"), help="Output directory for BVH/GLB/reports")
    parser.add_argument("--task-id", type=str, default=None, help="Output file stem (defaults to config filename stem)")
    parser.add_argument("--cyclic", action="store_true", help="Enable cyclic loop-continuity and duplicate-frame QA checks")
    parser.add_argument("--strict-qa", action="store_true", help="Fail on foot sliding, joint snapping, arm-limit violations, or limb-torso clipping")
    parser.add_argument("--trim-loop-frame", action="store_true", help="Trim closing duplicate frame in discrete BVH export to prevent 2-frame loop hitch")
    args = parser.parse_args(argv)

    if args.list_examples:
        print(json.dumps({"examples": list_examples()}, indent=2))
        return 0

    if args.example:
        config_path = EXAMPLES_DIR / f"{args.example}.json"
    elif args.config:
        config_path = args.config
    else:
        parser.error("Provide --config <file.json>, --example <name>, or --list-examples")
        return 2

    if not config_path.is_file():
        print(json.dumps({"passed": False, "error": f"Config file not found: {config_path}"}, indent=2))
        return 1

    config = json.loads(config_path.read_text(encoding="utf-8"))
    if args.cyclic or args.strict_qa or args.trim_loop_frame:
        qa = dict(config.get("qa") or {})
        if args.cyclic:
            qa["cyclic"] = True
        if args.strict_qa:
            qa["strict"] = True
        if args.trim_loop_frame:
            qa["trim_loop_frame"] = True
        config["qa"] = qa
    task_id = args.task_id or config_path.stem
    result = run_vibe_motion(config=config, out_dir=args.out_dir, task_id=task_id, mesh_path=args.mesh)
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
