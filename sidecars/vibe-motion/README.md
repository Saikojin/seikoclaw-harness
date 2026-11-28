# Vibe-Motion Sidecar (`vibe_motion_utils`)

CPU-only deterministic agentic rigging, skinning, and parametric motion generation engine vendored from **OpenDCAI / 3AGameFactory-Motion** ([`OpenDCAI/GameFactory-3A`](https://github.com/OpenDCAI/GameFactory-3A), arXiv: `2611.30013`, Apache License 2.0).

## Capabilities
- **Arbitrary Morphologies**: Humanoid, multiped (fox, horse), winged, axial, mixed-limb, and mechanical chains.
- **Deterministic Kinematic Executor**: Takes a compact JSON motion program (`rhythm`, `style`, `program` using `rest`, `rotation`, `aim`, `arm_arc`, `effector`, `spring`, `translate`) and produces BVH clips, optional skinned animated `.glb`, `vibe_report.json`, and `skin_report.json`.
- **Zero GPU Required**: Pure Python + NumPy + SciPy.

## Usage
Invoke via the SeikoClaw CLI wrapper:
```bash
python scripts/vibe_motion.py --list-examples
python scripts/vibe_motion.py --example male02_landing --out-dir artifacts/motion/male02
python scripts/vibe_motion.py --config path/to/motion.json --mesh path/to/model.glb --out-dir artifacts/motion/out
```

See [LICENSE](LICENSE) for the full Apache License 2.0 terms and `.agents/skills/vibe-motion/SKILL.md` for agent authoring rules.
