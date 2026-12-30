"""Generate motion and optional mesh artifacts from a skeleton and a rhythm / style / program description."""
from __future__ import annotations

from copy import deepcopy
import json
import numpy as np

from . import motion
from .bvh import clip_to_bvh_bytes

REQUIRED = ('skeleton', 'rhythm', 'style', 'program')
OPTIONAL = ('name', 'description', 'video', 'rigging', 'skinning', 'rig_quality', 'skin_quality', 'export',
            'skin_constraints', 'qa')
MESH_KEYS = {'rigging', 'skinning', 'rig_quality', 'skin_quality', 'export', 'skin_constraints'}

QA_OPTIONAL = (
    'cyclic',
    'strict',
    'trim_loop_frame',
    'max_foot_slide_ratio',
    'max_joint_step_degrees',
    'max_arm_limit_violation_degrees',
    'max_capsule_penetration_ratio',
    'max_loop_seam_degrees',
)


def _json(value):
    def convert(item):
        if isinstance(item, np.ndarray):
            return item.tolist()
        if isinstance(item, np.generic):
            return item.item()
        raise TypeError(f'Cannot serialize {type(item).__name__}')
    return json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False, default=convert)


def _keys(value, required, optional, label):
    if not isinstance(value, dict) or not set(required) <= set(value) or set(value) - set(required) - set(optional):
        raise ValueError(f'{label}: required {sorted(required)}, optional {sorted(optional)}')


def normalize_config(config):
    """Accept the motion spec directly or wrapped as {base?, motion: {...}, skeleton?}; ``base`` is only a label."""
    if isinstance(config, dict) and isinstance(config.get('motion'), dict):
        inner = {key: value for key, value in config.items() if key not in ('motion', 'base')}
        inner.update(config['motion'])
        return inner
    return config


def _chains(skeleton, program):
    names = list(skeleton['names'])
    chains = {}
    for key, spec in program['parts'].items():
        chains[key] = [names.index(j) if isinstance(j, str) else int(j) for j in spec['joints']]
    return chains


# An IK part whose target stays farther than this fraction of its chain length was not followed: the target is
# unreachable (e.g. an effector dragged to a ground plant while the body is airborne).
IK_RESIDUAL_FAILURE_RATIO = 0.1


def _unreachable_parts(skeleton, program, residuals):
    rest = np.asarray(skeleton['rest'], float)
    out = {}
    for key, chain in _chains(skeleton, program).items():
        if key not in residuals:
            continue
        length = float(np.linalg.norm(np.diff(rest[chain], axis=0), axis=1).sum())
        if length > 0 and residuals[key] > IK_RESIDUAL_FAILURE_RATIO * length:
            out[key] = round(float(residuals[key] / length), 4)
    return out


def _heading_poles_when_inverted(skeleton, program, world):
    """IK parts whose bend direction (pole) follows only the root heading while the body turns upside down; their
    knees / elbows then bend backwards relative to the body."""
    parents = np.asarray(skeleton['parents'])
    root = int(np.flatnonzero(parents < 0)[0])
    if float(np.min(np.asarray(world)[:, root, 1, 1])) >= 0:
        return []
    out = []
    for key, spec in program['parts'].items():
        op = spec.get('operator')
        if op == 'effector' and spec.get('params', {}).get('pole_frame', 'root') in ('root', 'world'):
            out.append(key)
        elif op in ('foot_swing', 'contact_path'):
            out.append(key)
    return out

def _evaluate_qa_gates(metrics, leg_length, qa_cfg, warnings):
    """Evaluate biomechanical motion QA checks (foot slide, joint snap, limits, clipping, loop continuity)."""
    qa = qa_cfg or {}
    if qa:
        _keys(qa, (), QA_OPTIONAL, 'qa')
    strict = bool(qa.get('strict', False))
    cyclic = bool(qa.get('cyclic', False))

    max_slide_ratio = float(qa.get('max_foot_slide_ratio', 0.15))
    max_step_deg = float(qa.get('max_joint_step_degrees', 35.0))
    max_arm_viol_deg = float(qa.get('max_arm_limit_violation_degrees', 0.5))
    max_capsule_ratio = float(qa.get('max_capsule_penetration_ratio', 0.01))
    max_loop_seam_deg = float(qa.get('max_loop_seam_degrees', 5.0))

    max_slide = max(metrics.get('contact_foot_max_speed', {}).values(), default=0.0)
    slide_ratio = float(max_slide / max(leg_length, 1e-6))
    max_step = float(metrics.get('max_joint_step_degrees', 0.0))
    arm_viol = float(metrics.get('arm_limit_max_violation_degrees', 0.0))
    max_clip = max(metrics.get('capsule_penetration_ratio', {}).values(), default=0.0)
    loop_seam = float(metrics.get('loop_end_to_start_max_degrees', 0.0))
    loop_wrap = float(metrics.get('loop_wrap_step_max_degrees', 0.0))

    qa_failures = []
    if slide_ratio > max_slide_ratio:
        warnings.append(
            f'Foot sliding detected during contact ({slide_ratio:.3f} leg/s > {max_slide_ratio:.3f}); '
            'tighten effector plants or lock plant_orient.'
        )
        if strict or 'max_foot_slide_ratio' in qa:
            qa_failures.append('foot_sliding')
    if max_step > max_step_deg:
        warnings.append(
            f'Joint snapping detected ({max_step:.1f} deg/frame > {max_step_deg:.1f}); '
            'enable refine.smooth despike_degrees or smooth curves.'
        )
        if strict or 'max_joint_step_degrees' in qa:
            qa_failures.append('joint_snapping')
    if arm_viol > max_arm_viol_deg:
        warnings.append(
            f'Arm anatomical joint limit exceeded ({arm_viol:.2f} deg > {max_arm_viol_deg:.2f}).'
        )
        if strict or 'max_arm_limit_violation_degrees' in qa:
            qa_failures.append('arm_limit_violation')
    if max_clip > max_capsule_ratio:
        warnings.append(
            f'Limb-torso capsule penetration detected ({max_clip:.3f} leg units > {max_capsule_ratio:.3f}); '
            'enable refine.collision and inspect front view at 0.25x speed.'
        )
        if strict or 'max_capsule_penetration_ratio' in qa:
            qa_failures.append('limb_torso_clipping')

    if cyclic:
        if loop_seam > max_loop_seam_deg:
            warnings.append(
                f'Cyclic loop seam discontinuity ({loop_seam:.2f} deg > {max_loop_seam_deg:.2f}) between first and last frames.'
            )
            qa_failures.append('loop_discontinuity')
        if loop_wrap > max_step_deg:
            warnings.append(
                f'Cyclic loop wrap velocity spike ({loop_wrap:.2f} deg > {max_step_deg:.1f}) across frame N-1 -> 0.'
            )
            if 'loop_discontinuity' not in qa_failures:
                qa_failures.append('loop_discontinuity')
        if metrics.get('loop_duplicate_end_frame') and not qa.get('trim_loop_frame', False):
            warnings.append(
                'Cyclic clip includes an identical closing frame (frame N == frame 0). '
                'For discrete frame playback (BVH / Blender / sprite sheets), enable qa.trim_loop_frame '
                'or set playback end to N-1 to avoid a 2-frame duplicate hitch.'
            )

    metrics['qa_summary'] = {
        'strict': strict,
        'cyclic': cyclic,
        'foot_slide_leg_per_s': round(slide_ratio, 4),
        'max_joint_step_degrees': round(max_step, 3),
        'arm_limit_max_violation_degrees': round(arm_viol, 3),
        'max_capsule_penetration_ratio': round(float(max_clip), 4),
        'loop_end_to_start_max_degrees': round(loop_seam, 3),
        'loop_wrap_step_max_degrees': round(loop_wrap, 3),
    }
    return qa_failures


def generate_vibe_motion(*, config, mesh=None):
    """Generate a clip (BVH, joint positions, report) and, with a mesh, rig / skin / GLB / OBJ artifacts.

    The program follows ``motion_utils/program.py`` (rhythm, style, program, refine). With a mesh, ``rig_quality`` and
    ``export.text`` are required; ``skeleton=null`` also requires ``rigging``. Supplying ``skinning`` opts into skin
    weights, the skin-feedback refinement of the motion and the animated GLB, and requires ``skin_quality`` and
    ``export.glb``. ``video`` (render options) is accepted and ignored.
    """
    config = deepcopy(normalize_config(config))
    _keys(config, REQUIRED, OPTIONAL, 'config')
    if mesh is None and MESH_KEYS.intersection(config):
        raise ValueError('Rigging, skinning, mesh quality and export settings require a mesh')
    if mesh is not None:
        if not {'rig_quality', 'export'} <= config.keys():
            raise ValueError('A mesh requires rig_quality and export settings')
        _keys(config['export'], ('text', 'glb') if 'skinning' in config else ('text',), (), 'export')
        _keys(config['export']['text'], ('precision', 'sum_tolerance', 'max_influences'), (), 'export.text')
    if ('skinning' in config) != ('skin_quality' in config):
        raise ValueError('skinning and skin_quality must be supplied together')
    if 'skin_constraints' in config and 'skinning' not in config:
        raise ValueError('skin_constraints requires skinning configuration')
    rig = None
    if config['skeleton'] is None:
        if mesh is None or 'rigging' not in config:
            raise ValueError('A skeleton or a mesh with rigging config is required')
        from .skeleton import fit_skeleton
        rig = fit_skeleton(mesh, config=config['rigging'])
        config['skeleton'] = {'name': rig.name, 'names': list(rig.joint_names),
                              'parents': rig.parents.tolist(), 'rest': rig.joints.tolist()}
    elif 'rigging' in config:
        raise ValueError('Provide either a skeleton or rigging, not both')
    skeleton, program = config['skeleton'], config['program']
    weights, artifacts = None, {}
    if mesh is not None:
        from . import skeleton as rigging, skinning
        from .rigging_utils.types import RigResult
        if rig is None:
            rig = RigResult(name=skeleton['name'], joints=np.asarray(skeleton['rest'], float),
                            parents=np.asarray(skeleton['parents']), joint_names=list(skeleton['names']),
                            chains=_chains(skeleton, program))
        if 'skinning' in config:
            constraints = config.get('skin_constraints', {})
            _keys(constraints, (), ('allowed_bones', 'weight_bias', 'anchors'), 'skin_constraints')
            weights = skinning.skin_mesh(mesh, rig, config=config['skinning'],
                                         cameras=(config.get('rigging') or {}).get('cameras'), **constraints)
            report = skinning.validate_skin(weights, mesh, rig, config=config['skin_quality'])
            artifacts['skin_report_json'] = _json({
                'parameters': config['skinning'], 'passed': skinning.report_passed(report),
                'stats': skinning.weight_stats(weights),
                'findings': [{'check': f.check, 'ok': bool(f.ok), 'value': f.value, 'detail': f.detail}
                             for f in report.findings]})
    result = motion.generate_clip(skeleton, rhythm=config['rhythm'], style=config['style'], program=program,
                                  mesh=mesh if weights is not None else None, skin=weights)
    clip, report = result.clip, result.report
    extent = max(float(np.ptp(np.asarray(skeleton['rest'], float), axis=0).max()), np.finfo(float).eps)
    metrics = report['metrics']
    metrics['failures'] = ([] if metrics['finite'] else ['non_finite_motion']) + (
        ['bone_length'] if metrics['bone_length_max_error'] > 1e-6 * extent else [])
    unreachable = _unreachable_parts(skeleton, program, metrics.get('ik_max_residual', {}))
    if unreachable:
        metrics['ik_unreachable_parts'] = unreachable
        metrics['failures'].append('ik_residual')
    inverted = _heading_poles_when_inverted(skeleton, program, result.result['world'])
    if inverted:
        report['warnings'].append(
            f'Body turns upside down but the bend direction of {inverted} follows only the root heading; '
            'set effector pole_frame to body so knees / elbows keep bending the same way relative to the body.')
    qa_cfg = config.get('qa') or {}
    qa_failures = _evaluate_qa_gates(metrics, float(result.blocks.leg_length), qa_cfg, report['warnings'])
    for code in qa_failures:
        if code not in metrics['failures']:
            metrics['failures'].append(code)
    bvh_clip = clip
    if qa_cfg.get('trim_loop_frame', False) and clip.num_frames >= 3:
        from .motion_utils import MotionClip
        bvh_clip = MotionClip(clip.template, clip.quats[:-1].copy(), clip.trans[:-1].copy(), clip.fps)
        metrics['bvh_trimmed_loop_frame'] = True
    else:
        metrics['bvh_trimmed_loop_frame'] = False
    positions = result.result['positions']
    artifacts.update(bvh_bytes=clip_to_bvh_bytes(bvh_clip), fps=float(clip.fps), joints=positions, clip=clip,
                     metrics=report['metrics'], warnings=list(report['warnings']), action=report['action'],
                     frames=bvh_clip.num_frames, notes=list(report['warnings']), motion=result)
    if mesh is not None:
        text = config['export']['text']
        if weights is not None:
            from .rigging_utils.export import animated_glb
            from .motion_utils.asset import verify_export
            glb = animated_glb(mesh, rig, weights, clip, config=config['export']['glb'])
            artifacts['animated_glb_bytes'] = glb
            report['export'] = verify_export(glb, clip, mesh, weights, rig, position_tolerance=1e-5 * max(
                1., float(np.ptp(np.asarray(skeleton['rest'], float), axis=0).max())), time_tolerance=1e-6)
        artifacts.update(rig_text=rigging.rig_to_text(rig, skin=weights, **text),
                         skeleton_text=rigging.skeleton_to_text(rig, precision=text['precision']),
                         mesh_obj_bytes=rigging.mesh_to_obj(mesh, precision=text['precision']).encode('utf-8'),
                         rig_report_json=_json(rigging.evaluate_skeleton(mesh, rig, config=config['rig_quality'])))
        artifacts['notes'].extend(rig.notes)
    report.update(name=config.get('name', ''), description=config.get('description', ''), skeleton=skeleton,
                  skinned=weights is not None)
    artifacts['vibe_report_json'] = _json(report)
    return artifacts


__all__ = ['generate_vibe_motion', 'normalize_config']
