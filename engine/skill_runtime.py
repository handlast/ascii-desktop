"""Bridge declarative skill effects to bounded scene mutation."""

from __future__ import annotations

import skill_composition


def apply_environment(game, skill_id, center, radius, *, power_multiplier=1.0):
    """Apply a skill's declared environment response and return touched cells."""
    spec = skill_composition.COMPONENTS.get(skill_id)
    destruction = spec.destruction if spec is not None else None
    if destruction is None:
        return 0
    effect_radius = min(
        destruction.max_radius,
        max(0.0, float(radius)) * destruction.radius_scale,
    )
    return game.destruct_environment(
        destruction.mode,
        center,
        effect_radius,
        strength=destruction.strength_scale * float(power_multiplier),
    )
