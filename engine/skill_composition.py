"""Order-independent skill composition rules for the two-button loadout."""

from __future__ import annotations

from dataclasses import dataclass

import skill_effects


COMPONENTS = {
    "spatial_slash": skill_effects.SPATIAL_SLASH,
    "golden_chain": skill_effects.GOLDEN_CHAIN,
    "black_hole": skill_effects.BLACK_HOLE,
}

COMPONENT_LABELS = {
    "spatial_slash": "空间斩击",
    "golden_chain": "金锁链",
    "black_hole": "黑洞",
}
COMPONENT_ACTIONS = {
    "spatial_slash": "slash",
    "golden_chain": "freeze",
    "black_hole": "attract",
}
COMPONENT_SIGILS = {
    "spatial_slash": "//",
    "golden_chain": "8=",
    "black_hole": "@@",
}
COMPONENT_ACCENTS = {
    "spatial_slash": "#ffc45d",
    "golden_chain": "#ffe58a",
    "black_hole": "#b58cff",
}
COMPOSITE_ACCENTS = {
    "time-slash": "#75e8ff",
    "gravity-cut": "#ff9d63",
    "gravity-bind": "#85e7c5",
}
COMPOSITE_SIGILS = {
    "time-slash": "T|",
    "gravity-cut": "@/",
    "gravity-bind": "@8",
}


@dataclass(frozen=True)
class CompositeSkill:
    identifier: str
    label: str
    components: tuple[str, ...]
    timing: str
    actions: tuple[str, ...]
    delay_seconds: float = 0.0
    vector_controls: tuple[skill_effects.VectorControlSpec, ...] = ()
    channels: tuple[str, ...] = ()

    def __post_init__(self):
        if not self.components or not self.actions:
            raise ValueError("composite skills require components and actions")
        if self.timing not in ("simultaneous", "delayed"):
            raise ValueError("unknown composite timing")
        if self.delay_seconds < 0.0:
            raise ValueError("composite delay must be non-negative")


def composite_visual(composite):
    """Return a stable ASCII sigil and accent for HUD and editor presentation."""
    return (
        COMPOSITE_SIGILS.get(
            composite.identifier,
            "+".join(COMPONENT_SIGILS[name] for name in composite.components),
        ),
        COMPOSITE_ACCENTS.get(
            composite.identifier,
            COMPONENT_ACCENTS[composite.components[0]],
        ),
    )


_EXPLICIT_RULES = {
    frozenset(("spatial_slash", "golden_chain")): CompositeSkill(
        identifier="time-slash",
        label="时间斩击",
        components=("spatial_slash", "golden_chain"),
        timing="delayed",
        actions=("slash", "freeze"),
        delay_seconds=2.2,
        vector_controls=(
            skill_effects.SPATIAL_SLASH.vector_control,
            skill_effects.GOLDEN_CHAIN.vector_control,
        ),
        channels=("hp_damage", "poise_damage", "terrain", "control"),
    ),
    frozenset(("spatial_slash", "black_hole")): CompositeSkill(
        identifier="gravity-cut",
        label="引力断界",
        components=("spatial_slash", "black_hole"),
        timing="simultaneous",
        actions=("attract", "slash"),
        vector_controls=(
            skill_effects.BLACK_HOLE.vector_control,
            skill_effects.SPATIAL_SLASH.vector_control,
        ),
        channels=("movement", "hp_damage", "poise_damage", "terrain"),
    ),
    frozenset(("golden_chain", "black_hole")): CompositeSkill(
        identifier="gravity-bind",
        label="引力缚锁",
        components=("golden_chain", "black_hole"),
        timing="simultaneous",
        actions=("attract", "freeze"),
        vector_controls=(
            skill_effects.BLACK_HOLE.vector_control,
            skill_effects.GOLDEN_CHAIN.vector_control,
        ),
        channels=("movement", "control", "poise_damage"),
    ),
}


def compose_skills(component_ids):
    """Compose one or two skill cores without depending on slot order."""
    unique = tuple(dict.fromkeys(component_ids))
    if not 1 <= len(unique) <= 2:
        raise ValueError("a skill slot must contain one or two components")
    unknown = set(unique) - set(COMPONENTS)
    if unknown:
        raise ValueError(f"unknown skill components: {sorted(unknown)}")
    ordered = tuple(sorted(unique))
    explicit = _EXPLICIT_RULES.get(frozenset(ordered))
    if explicit is not None:
        return explicit
    if len(ordered) == 1:
        identifier = ordered[0]
        spec = COMPONENTS[identifier]
        action = COMPONENT_ACTIONS[identifier]
        return CompositeSkill(
            identifier=identifier,
            label=COMPONENT_LABELS[identifier],
            components=ordered,
            timing="simultaneous",
            actions=(action,),
            vector_controls=(spec.vector_control,),
            channels=spec.channels,
        )

    # Future components combine by a deterministic additive rule until an
    # explicit interaction is registered.
    labels = tuple(COMPONENT_LABELS[name] for name in ordered)
    channels = []
    actions = []
    vector_controls = []
    for component in ordered:
        spec = COMPONENTS[component]
        for channel in spec.channels:
            if channel not in channels:
                channels.append(channel)
        action = COMPONENT_ACTIONS[component]
        if action not in actions:
            actions.append(action)
        vector_controls.append(spec.vector_control)
    return CompositeSkill(
        identifier="+".join(ordered),
        label=" × ".join(labels),
        components=ordered,
        timing="simultaneous",
        actions=tuple(actions),
        vector_controls=tuple(vector_controls),
        channels=tuple(channels),
    )
