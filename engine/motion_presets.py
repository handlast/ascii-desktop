"""Composable motion presets for glyph-vector animals.

Presets only generate the existing ``glyph-motion/1`` tracks. They do not add
runtime branches or bypass the CPU/GPU evaluators.
"""

from __future__ import annotations

import math

import glyph_vectors as gv


def motion(base_pose=None, tracks=None, effects=None):
    result = {
        "format": gv.MOTION_FORMAT,
        "tracks": list(tracks or ()),
    }
    if base_pose:
        result["base_pose"] = base_pose
    if effects:
        result["effects"] = list(effects)
    return result


def combine(*motions):
    """Combine presets while preserving their base pose and track order."""
    result = motion()
    for item in motions:
        if item.get("format") != gv.MOTION_FORMAT:
            raise ValueError("动作预设必须使用 glyph-motion/1")
        if "base_pose" in item:
            if "base_pose" in result:
                raise ValueError("只能合并一份 base_pose")
            result["base_pose"] = dict(item["base_pose"])
        result["tracks"].extend(item.get("tracks", ()))
        if item.get("effects"):
            result.setdefault("effects", []).extend(item["effects"])
    return result


def sine(target, amplitude, omega, phase=0.0):
    return {
        "target": list(target),
        "mode": "sine",
        "amplitude": amplitude,
        "omega": omega,
        "phase": phase,
    }


def linear(target, rate):
    return {
        "target": list(target),
        "mode": "linear",
        "rate": rate,
    }


def pulse(target, delta, omega, phase=0.0):
    """Oscillate smoothly between rest and rest+delta using existing sine tracks."""
    return [sine(target, delta / 2, 0, math.pi / 2),
            sine(target, -delta / 2, omega, math.pi / 2 + phase)]


def gait(legs, *, omega=7.0, swing=0.35, body_bob=0.42, stride_axis=2):
    """Animate rigged legs from ``leg_id`` to its phase offset.

    Leg swing uses rotation around ``stride_axis``. Positive and negative
    rotation naturally produce the forward reach and foot lift required by a
    simple side-view walk. Pair the diagonal legs' phases for a trot.
    """
    if not legs:
        raise ValueError("gait 至少需要一条腿")
    tracks = [
        sine(("bones", leg, stride_axis), swing, omega, phase)
        for leg, phase in legs.items()
    ]
    tracks.append(sine(("anchor", 1), -body_bob, omega * 2))
    return motion(tracks=tracks)


def tail_wave(bones, *, axis=2, amplitude=0.18, omega=3.0, phase_step=0.55):
    """Send a wave from tail root toward tip by delaying each bone."""
    tracks = [
        sine(
            ("bones", bone, axis),
            amplitude * (0.55 + 0.45 * index / max(1, len(bones) - 1)),
            omega,
            -phase_step * index,
        )
        for index, bone in enumerate(bones)
    ]
    return motion(tracks=tracks)


def body_wave(bones, *, axis=2, amplitude=0.10, omega=1.8, phase_step=0.42):
    """Crawl/swim wave over a chain ordered from tail to head."""
    return tail_wave(
        bones,
        axis=axis,
        amplitude=amplitude,
        omega=omega,
        phase_step=phase_step,
    )


def crawl(limbs, spine=(), *, omega=4.0, swing=0.22, wave_amplitude=0.08):
    """Low alternating limb motion with a body wave."""
    if not limbs:
        raise ValueError("crawl 至少需要一条肢体")
    tracks = [
        sine(("bones", limb, 2), swing, omega, phase)
        for limb, phase in limbs.items()
    ]
    if spine:
        result = body_wave(
            spine,
            axis=2,
            amplitude=wave_amplitude,
            omega=omega * 0.55,
            phase_step=0.62,
        )
        tracks.extend(result["tracks"])
    tracks.append(sine(("anchor", 1), -abs(swing) * 0.22, omega * 2))
    return motion(tracks=tracks)


def flip(base_pose=None, *, axis=0, period=2.4):
    """Continuous rigid flip around one entity-local axis."""
    if period <= 0:
        raise ValueError("翻转周期必须大于 0")
    return motion(
        base_pose,
        [linear(("rotation", axis), math.tau / period)],
    )


def upright_idle(
    base_pose,
    *,
    sway=0.05,
    omega=1.3,
    head_bone=None,
    head_turn=0.14,
):
    """Stable upright pose with gentle body sway and optional head look."""
    tracks = [
        sine(("rotation", 1), sway, omega, -0.4),
        sine(("rotation", 2), sway * 0.55, omega * 1.3, 0.7),
    ]
    if head_bone:
        tracks.extend([
            sine(("bones", head_bone, 1), head_turn, omega * 0.8),
            sine(("bones", head_bone, 2), head_turn * 0.45, omega * 0.6, 1.1),
        ])
    return motion(base_pose, tracks)
