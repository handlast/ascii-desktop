"""Kinematic presets for character models, not physical control code."""

import math

from motion_presets import linear, motion, pulse


def hinge_cycle(bone, *, axis, sweep_deg, frequency_hz, phase_deg=0):
    return motion(tracks=pulse(("bones", bone, axis), math.radians(sweep_deg),
                               math.tau * frequency_hz, math.radians(phase_deg)))


def motor_spin(bone, *, axis, rpm):
    return motion(tracks=[linear(("bones", bone, axis), math.tau * rpm / 60)])


def linear_slide(*, axis, stroke_units, frequency_hz, phase_deg=0):
    return motion(tracks=pulse(("anchor", axis), stroke_units, math.tau * frequency_hz,
                               math.radians(phase_deg)))


def gripper_cycle(jaws, *, axis, opening_deg, frequency_hz, phase_deg=0):
    omega, phase = math.tau * frequency_hz, math.radians(phase_deg)
    angle = math.radians(opening_deg) / 2
    left, right = jaws
    return motion(tracks=[
        *pulse(("bones", left, axis), angle, omega, phase),
        *pulse(("bones", right, axis), -angle, omega, phase),
    ])


def gear_pair(gears, *, axis, driver_teeth, driven_teeth, rpm):
    driver, follower = gears
    speed = math.tau * rpm / 60
    # External gears reverse direction. This is a speed constraint only.
    return motion(tracks=[
        linear(("bones", driver, axis), speed),
        linear(("bones", follower, axis), -speed * driver_teeth / driven_teeth),
    ])
