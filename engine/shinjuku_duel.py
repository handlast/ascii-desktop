"""Canonical Shinjuku Showdown 3v1 characters, Smooth-SDF sculpts & balanced combat mechanics:
- Gojo Satoru (五条悟): 1800 HP, Infinity passive (-80% non-piercing), Lapse Blue (3.2x vs Agito),
  Reversal Red, Black Flash (+95 HP RCT & +25% next-cast zone), Unlimited Void (0.01s Domain Clash),
  Unlimited Hollow Purple (165 dmg AoE erasure).
- Ryomen Sukuna (两面宿傩): 1850 HP, Domain Amplification (pierces Infinity), Dismantle, Cleave,
  Malevolent Shrine (Domain Clash), Ten Shadows: Summon Mahoraga (<70% HP) & Summon Merged Beast
  Agito (<55% HP) for canonical 3v1, Fuga Flame, World-Cutting Slash (<38% HP or after adaptation).
- Merged Beast Agito (嵌合兽·颚吐): 720 HP, Smooth-SDF Nue wings + Great Serpent tail + Round Deer
  antlers, Round Deer RCT healing (+55 self / +45 ally), Nue Lightning, Serpent Lash.
"""

from __future__ import annotations

import math
from collections import defaultdict

import numpy as np

import boss_ai
import mesh_sculptor
import scene_destruction
import world_boss
import world_runtime


GOJO_PRESET = "gojo_satoru"
SUKUNA_PRESET = "ryomen_sukuna"
AGITO_PRESET = "merged_beast_agito"


# ---------------------------------------------------------------------------
# Smooth-SDF 3D Character Sculpts (Gojo, Sukuna, Merged Beast Agito)
# ---------------------------------------------------------------------------

def add_gojo_satoru(
    builder,
    ground_fn,
    x=world_boss.ARENA_CENTER[0],
    z=world_boss.ARENA_CENTER[1],
    identifier="gojo-satoru",
):
    """Smooth-SDF sculpted Gojo Satoru (Shinjuku compression shirt, spiky white hair, Six Eyes aura)."""
    start, base, parts = len(builder.glyphs), ground_fn(x, z), defaultdict(list)

    def gojo_sdf(p: np.ndarray):
        d_chest = mesh_sculptor._sd_ellipsoid(p, (0.0, 10.2, 0.1), (1.75, 1.55, 1.10))
        d_waist = mesh_sculptor._sd_capsule(p, (0.0, 6.4, 0.0), (0.0, 9.6, 0.1), 1.05, 1.48)
        d_neck = mesh_sculptor._sd_capsule(p, (0.0, 11.4, 0.1), (0.0, 12.6, 0.2), 0.58, 0.50)
        d_shirt = mesh_sculptor._smin(mesh_sculptor._smin(d_chest, d_waist, 0.45), d_neck, 0.35)

        d_head = mesh_sculptor._sd_ellipsoid(p, (0.0, 13.5, 0.25), (0.88, 1.05, 0.92))
        d_hair = mesh_sculptor._sd_ellipsoid(p, (0.0, 14.3, 0.05), (1.05, 0.72, 1.05))
        for sp_x, sp_y, sp_z in (
            (-0.85, 15.1, 0.2), (-0.35, 15.4, 0.4), (0.35, 15.4, 0.4),
            (0.85, 15.1, 0.2), (0.0, 15.2, -0.7),
        ):
            d_hair = mesh_sculptor._smin(
                d_hair,
                mesh_sculptor._sd_capsule(p, (sp_x * 0.5, 14.2, 0.0), (sp_x * 1.45, sp_y, sp_z), 0.36, 0.08),
                0.22,
            )

        d_arm_r = mesh_sculptor._smin(
            mesh_sculptor._sd_capsule(p, (1.85, 10.6, 0.1), (2.9, 9.8, 1.5), 0.62, 0.48),
            mesh_sculptor._sd_capsule(p, (2.9, 9.8, 1.5), (2.4, 10.8, 3.8), 0.48, 0.36),
            0.30,
        )
        d_arm_l = mesh_sculptor._smin(
            mesh_sculptor._sd_capsule(p, (-1.85, 10.6, 0.1), (-3.1, 8.6, -0.3), 0.62, 0.48),
            mesh_sculptor._sd_capsule(p, (-3.1, 8.6, -0.3), (-3.4, 6.8, 0.8), 0.48, 0.38),
            0.30,
        )
        d_skin = np.minimum(d_head, np.minimum(d_arm_r, d_arm_l))

        d_pants = mesh_sculptor._smin(
            mesh_sculptor._sd_ellipsoid(p, (0.0, 5.8, 0.0), (1.35, 0.95, 1.05)),
            mesh_sculptor._sd_capsule(p, (-0.85, 5.6, 0.0), (-1.55, 0.4, 0.7), 0.85, 0.58),
            0.35,
        )
        d_pants = mesh_sculptor._smin(
            d_pants,
            mesh_sculptor._sd_capsule(p, (0.85, 5.6, 0.0), (1.45, 0.4, -0.6), 0.85, 0.58),
            0.35,
        )
        d_orb = mesh_sculptor._sd_ellipsoid(p, (2.4, 11.1, 4.7), (0.72, 0.72, 0.72))

        stack = np.stack((d_shirt, d_skin, d_hair, d_pants, d_orb), axis=1)
        return np.min(stack, axis=1), np.argmin(stack, axis=1)

    pts, normals, pids = mesh_sculptor._extract_sdf_surface(
        gojo_sdf, (-4.2, -0.2, -2.5), (4.2, 16.0, 5.8), (48, 72, 36), band=0.20
    )
    part_meta = {
        0: ("gojo-torso", (75, 165, 225), (170, 245, 255), 0.28),
        1: ("gojo-arm", (236, 224, 214), (160, 225, 255), 0.05),
        2: ("gojo-head-hair", (255, 255, 255), (190, 245, 255), 0.45),
        3: ("gojo-legs", (210, 235, 255), (160, 235, 255), 0.18),
        4: ("gojo-infinity-orb", (145, 228, 255), (220, 170, 255), 0.45),
    }
    chars = " .:-=+*#%@"
    for pid, (pname, rgb, rim, emissive) in part_meta.items():
        mask = pids == pid
        if not np.any(mask):
            continue
        sub_pts, sub_norm = pts[mask], normals[mask]
        colors = mesh_sculptor._sculpt_shade_hex(rgb, sub_norm, rim_rgb=rim, emissive=emissive)
        lit = np.clip(sub_norm @ np.array([0.42, 0.70, 0.58], np.float32), 0.0, 1.0)
        for i in range(len(sub_pts)):
            ch = "@" if pid == 4 else chars[min(9, max(4, int(lit[i] * 6) + 4))]
            world_boss._add_glyph(
                builder, parts,
                (x + float(sub_pts[i, 0]), base + float(sub_pts[i, 1]), z + float(sub_pts[i, 2])),
                (float(sub_norm[i, 0]), float(sub_norm[i, 1]), float(sub_norm[i, 2])),
                ch, colors[i], pname,
            )

    actor = world_boss._make_boss_actor(
        builder, start, base, x, z, GOJO_PRESET, identifier,
        1800.0, 520.0, 1.38, 7.5, (1.0, 0.0), 3.0, parts,
    )
    actor.ai_archetype = "gojo_satoru"
    return actor


def add_ryomen_sukuna(
    builder,
    ground_fn,
    x=world_boss.ARENA_CENTER[0],
    z=world_boss.ARENA_CENTER[1],
    identifier="ryomen-sukuna",
):
    """Smooth-SDF sculpted Ryomen Sukuna (Shinjuku kimono haori, dark obi, crimson aura, pink hair)."""
    start, base, parts = len(builder.glyphs), ground_fn(x, z), defaultdict(list)

    def sukuna_sdf(p: np.ndarray):
        d_haori = mesh_sculptor._smin(
            mesh_sculptor._sd_ellipsoid(p, (0.0, 10.4, 0.0), (2.25, 1.85, 1.35)),
            mesh_sculptor._sd_capsule(p, (0.0, 6.8, 0.0), (0.0, 10.0, 0.0), 1.45, 1.95),
            0.50,
        )
        d_obi = mesh_sculptor._sd_ellipsoid(p, (0.0, 7.0, 0.05), (1.68, 0.72, 1.38))

        d_head = mesh_sculptor._sd_ellipsoid(p, (0.0, 13.5, 0.2), (0.90, 1.06, 0.94))
        d_hair = mesh_sculptor._sd_ellipsoid(p, (0.0, 14.3, -0.15), (1.02, 0.68, 1.06))
        for sp_x, sp_y, sp_z in ((-0.75, 15.1, -0.6), (0.0, 15.3, -0.8), (0.75, 15.1, -0.6)):
            d_hair = mesh_sculptor._smin(
                d_hair,
                mesh_sculptor._sd_capsule(p, (sp_x * 0.5, 14.2, -0.1), (sp_x * 1.4, sp_y, sp_z), 0.35, 0.09),
                0.22,
            )

        d_arm_l = mesh_sculptor._smin(
            mesh_sculptor._sd_capsule(p, (-2.1, 10.8, 0.0), (-3.2, 9.2, 1.2), 0.72, 0.55),
            mesh_sculptor._sd_capsule(p, (-3.2, 9.2, 1.2), (-1.4, 9.8, 2.8), 0.55, 0.42),
            0.35,
        )
        d_arm_r = mesh_sculptor._smin(
            mesh_sculptor._sd_capsule(p, (2.1, 10.8, 0.0), (3.4, 9.0, 1.3), 0.72, 0.55),
            mesh_sculptor._sd_capsule(p, (3.4, 9.0, 1.3), (1.5, 9.8, 2.9), 0.55, 0.42),
            0.35,
        )
        d_haori = mesh_sculptor._smin(mesh_sculptor._smin(d_haori, d_arm_l, 0.38), d_arm_r, 0.38)

        d_hakama = mesh_sculptor._smin(
            mesh_sculptor._sd_capsule(p, (-0.95, 6.2, 0.0), (-1.75, 0.4, 0.6), 1.15, 0.75),
            mesh_sculptor._sd_capsule(p, (0.95, 6.2, 0.0), (1.75, 0.4, -0.5), 1.15, 0.75),
            0.42,
        )
        d_aura = mesh_sculptor._sd_torus_xy(p, (0.0, 11.8, -1.6), 2.8, 0.20, tilt_x=0.12)

        stack = np.stack((d_haori, d_obi, d_head, d_hair, d_hakama, d_aura), axis=1)
        return np.min(stack, axis=1), np.argmin(stack, axis=1)

    pts, normals, pids = mesh_sculptor._extract_sdf_surface(
        sukuna_sdf, (-4.4, -0.2, -2.6), (4.4, 16.0, 3.8), (48, 72, 34), band=0.20
    )
    part_meta = {
        0: ("sukuna-haori", (232, 224, 218), (255, 110, 125), 0.04),
        1: ("sukuna-obi", (34, 24, 34), (255, 95, 115), 0.0),
        2: ("sukuna-head", (236, 216, 206), (255, 120, 130), 0.05),
        3: ("sukuna-hair", (245, 138, 164), (255, 185, 205), 0.18),
        4: ("sukuna-hakama", (28, 24, 36), (220, 80, 105), 0.0),
        5: ("sukuna-shrine-aura", (255, 58, 78), (255, 180, 150), 0.42),
    }
    chars = " .:-=+*#%@"
    for pid, (pname, rgb, rim, emissive) in part_meta.items():
        mask = pids == pid
        if not np.any(mask):
            continue
        sub_pts, sub_norm = pts[mask], normals[mask]
        colors = mesh_sculptor._sculpt_shade_hex(rgb, sub_norm, rim_rgb=rim, emissive=emissive)
        lit = np.clip(sub_norm @ np.array([0.42, 0.70, 0.58], np.float32), 0.0, 1.0)
        for i in range(len(sub_pts)):
            ch = "*" if pid == 5 else chars[min(9, max(4, int(lit[i] * 6) + 4))]
            world_boss._add_glyph(
                builder, parts,
                (x + float(sub_pts[i, 0]), base + float(sub_pts[i, 1]), z + float(sub_pts[i, 2])),
                (float(sub_norm[i, 0]), float(sub_norm[i, 1]), float(sub_norm[i, 2])),
                ch, colors[i], pname,
            )

    actor = world_boss._make_boss_actor(
        builder, start, base, x, z, SUKUNA_PRESET, identifier,
        1850.0, 540.0, 1.35, 7.6, (1.0, 0.0), 3.0, parts,
    )
    actor.ai_archetype = "ryomen_sukuna"
    return actor


def add_merged_beast_agito(
    builder,
    ground_fn,
    x=world_boss.ARENA_CENTER[0],
    z=world_boss.ARENA_CENTER[1],
    identifier="merged-beast-agito",
):
    """Smooth-SDF Merged Beast Agito (Nue lightning wings + Great Serpent tail + Round Deer antlers)."""
    start, base, parts = len(builder.glyphs), ground_fn(x, z), defaultdict(list)

    def agito_sdf(p: np.ndarray):
        # Agile predatory torso + muscular shoulders
        d_body = mesh_sculptor._smin(
            mesh_sculptor._sd_ellipsoid(p, (0.0, 10.6, 0.2), (1.75, 1.65, 1.25)),
            mesh_sculptor._sd_capsule(p, (0.0, 6.8, 0.0), (0.0, 10.0, 0.2), 1.02, 1.48),
            0.48,
        )
        # Clawed limbs
        d_arms = np.minimum(
            mesh_sculptor._sd_capsule(p, (-1.9, 10.8, 0.2), (-3.8, 8.2, 2.2), 0.62, 0.36),
            mesh_sculptor._sd_capsule(p, (1.9, 10.8, 0.2), (3.8, 8.2, 2.2), 0.62, 0.36),
        )
        d_legs = np.minimum(
            mesh_sculptor._sd_capsule(p, (-0.9, 6.6, 0.0), (-1.7, 0.5, 0.6), 0.82, 0.52),
            mesh_sculptor._sd_capsule(p, (0.9, 6.6, 0.0), (1.7, 0.5, -0.5), 0.82, 0.52),
        )
        d_body = mesh_sculptor._smin(mesh_sculptor._smin(d_body, d_arms, 0.35), d_legs, 0.38)

        # Skull mask + Round Deer branching antlers
        d_head = mesh_sculptor._sd_ellipsoid(p, (0.0, 13.3, 0.4), (0.95, 1.12, 1.05))
        d_antlers = mesh_sculptor._sd_capsule(p, (-0.6, 14.0, 0.2), (-2.6, 16.5, -0.4), 0.24, 0.08)
        d_antlers = np.minimum(d_antlers, mesh_sculptor._sd_capsule(p, (0.6, 14.0, 0.2), (2.6, 16.5, -0.4), 0.24, 0.08))
        d_antlers = np.minimum(d_antlers, mesh_sculptor._sd_capsule(p, (-1.6, 15.2, -0.1), (-1.2, 16.8, 0.6), 0.16, 0.06))
        d_antlers = np.minimum(d_antlers, mesh_sculptor._sd_capsule(p, (1.6, 15.2, -0.1), (1.2, 16.8, 0.6), 0.16, 0.06))

        # Sweeping Nue lightning wings
        d_wings = mesh_sculptor._sd_capsule(p, (-1.4, 11.4, -0.4), (-6.8, 15.2, -2.2), 0.72, 0.14)
        d_wings = np.minimum(d_wings, mesh_sculptor._sd_capsule(p, (1.4, 11.4, -0.4), (6.8, 15.2, -2.2), 0.72, 0.14))
        d_wings = np.minimum(d_wings, mesh_sculptor._sd_capsule(p, (-2.2, 10.6, -0.5), (-5.8, 11.8, -1.8), 0.56, 0.12))
        d_wings = np.minimum(d_wings, mesh_sculptor._sd_capsule(p, (2.2, 10.6, -0.5), (5.8, 11.8, -1.8), 0.56, 0.12))

        # Coiling Great Serpent tail sweeping out behind
        d_tail = mesh_sculptor._smin(
            mesh_sculptor._sd_capsule(p, (0.0, 6.6, -0.6), (2.8, 4.6, -3.6), 0.68, 0.52),
            mesh_sculptor._sd_capsule(p, (2.8, 4.6, -3.6), (-1.2, 6.2, -5.2), 0.52, 0.28),
            0.40,
        )

        stack = np.stack((d_body, d_head, d_antlers, d_wings, d_tail), axis=1)
        return np.min(stack, axis=1), np.argmin(stack, axis=1)

    pts, normals, pids = mesh_sculptor._extract_sdf_surface(
        agito_sdf, (-7.2, -0.2, -5.8), (7.2, 17.2, 2.8), (52, 66, 34), band=0.21
    )
    part_meta = {
        0: ("agito-body", (52, 56, 78), (115, 225, 255), 0.04),
        1: ("agito-head", (235, 232, 224), (150, 240, 255), 0.12),
        2: ("agito-antlers", (245, 215, 130), (255, 248, 200), 0.24),
        3: ("agito-nue-wings", (95, 220, 255), (200, 250, 255), 0.35),
        4: ("agito-serpent-tail", (70, 145, 118), (140, 255, 205), 0.10),
    }
    chars = " .:-=+*#%@"
    for pid, (pname, rgb, rim, emissive) in part_meta.items():
        mask = pids == pid
        if not np.any(mask):
            continue
        sub_pts, sub_norm = pts[mask], normals[mask]
        colors = mesh_sculptor._sculpt_shade_hex(rgb, sub_norm, rim_rgb=rim, emissive=emissive)
        lit = np.clip(sub_norm @ np.array([0.42, 0.70, 0.58], np.float32), 0.0, 1.0)
        for i in range(len(sub_pts)):
            ch = "^" if pid == 3 else chars[min(9, max(4, int(lit[i] * 6) + 4))]
            world_boss._add_glyph(
                builder, parts,
                (x + float(sub_pts[i, 0]), base + float(sub_pts[i, 1]), z + float(sub_pts[i, 2])),
                (float(sub_norm[i, 0]), float(sub_norm[i, 1]), float(sub_norm[i, 2])),
                ch, colors[i], pname,
            )

    actor = world_boss._make_boss_actor(
        builder, start, base, x, z, AGITO_PRESET, identifier,
        720.0, 260.0, 1.45, 7.2, (1.0, 0.0), 3.0, parts,
    )
    actor.ai_archetype = "merged_beast_agito"
    return actor


# ---------------------------------------------------------------------------
# Rebalanced Canonical Shinjuku 3v1 AI Profiles & Lore Combat Hooks
# ---------------------------------------------------------------------------

GOJO_AI_PROFILE = boss_ai.AIProfile(
    archetype="gojo_satoru",
    preferred_range=18.0,
    move_speed=16.8,
    attack_cooldown=3.10,
    telegraph_time=0.82,
    skills=(
        "lapse_blue",
        "reversal_red",
        "black_flash",
        "unlimited_void",
        "unlimited_purple",
    ),
    knockback_power=24.0,
    vision_range=92.0,
    snipe_skill="hollow_purple",
    snipe_range=84.0,
    ranged_skills=("lapse_blue", "reversal_red", "hollow_purple"),
    has_gap_closer=True,
    dash_cooldown=2.8,
)

SUKUNA_AI_PROFILE = boss_ai.AIProfile(
    archetype="ryomen_sukuna",
    preferred_range=16.0,
    move_speed=16.0,
    attack_cooldown=2.65,
    telegraph_time=0.78,
    skills=(
        "domain_amplification",
        "dismantle",
        "cleave",
        "black_flash",
        "malevolent_shrine",
        "summon_mahoraga",
        "summon_agito",
        "fuga_flame",
        "world_cutting_slash",
    ),
    knockback_power=22.0,
    vision_range=70.0,
    snipe_skill="dismantle",
    snipe_range=55.0,
    ranged_skills=("dismantle", "fuga_flame", "world_cutting_slash"),
    has_gap_closer=True,
    dash_cooldown=3.0,
)

AGITO_AI_PROFILE = boss_ai.AIProfile(
    archetype="merged_beast_agito",
    preferred_range=8.5,
    move_speed=10.2,
    attack_cooldown=1.40,
    telegraph_time=0.32,
    skills=(
        "agito_nue_lightning",
        "agito_serpent_lash",
        "agito_deer_rct",
    ),
    knockback_power=14.0,
)

SHINJUKU_SKILLS = {
    "lapse_blue":           (34.0,  "gravity",     "uproot", 7.4,  1.25),
    "reversal_red":         (44.0,  "force",       "blast",  7.0,  1.40),
    "black_flash":          (52.0,  "impact",      "blast",  6.2,  1.45),
    "unlimited_void":       (44.0,  "void",        "uproot", 10.5, 1.35),
    "unlimited_purple":     (105.0, "void",        "erase",  14.0, 1.90),
    "domain_amplification": (58.0,  "pierce",      "blast",  5.2,  1.20),
    "dismantle":            (42.0,  "slash",       "shred",  6.4,  1.15),
    "cleave":               (62.0,  "slash",       "shred",  6.0,  1.30),
    "malevolent_shrine":    (76.0,  "slash",       "shred",  12.0, 1.45),
    "summon_mahoraga":      (24.0,  "shadow",      "uproot", 6.0,  1.15),
    "summon_agito":         (24.0,  "shadow",      "uproot", 6.0,  1.15),
    "fuga_flame":           (92.0,  "fire",        "blast",  8.8,  1.60),
    "world_cutting_slash":  (145.0, "world_slash", "erase",  12.0, 1.85),
    "agito_nue_lightning":  (50.0,  "lightning",   "blast",  6.5,  1.20),
    "agito_serpent_lash":   (44.0,  "impact",      "shred",  6.0,  1.15),
    "agito_deer_rct":       (18.0,  "rct",         "uproot", 4.0,  0.80),
}


INNATE_CT_SKILLS = {
    "lapse_blue", "reversal_red", "hollow_purple", "unlimited_purple", "unlimited_void",
    "cleave", "dismantle", "fuga_flame", "malevolent_shrine", "world_cutting_slash",
}


def _shinjuku_pick_skill(actor, target, profile: boss_ai.AIProfile) -> str | None:
    """Canonical Shinjuku progression: 1v1 Domain Clashes -> CT Burnout CQC -> Endgame 1v3 Summons!"""
    hp_ratio = actor.hp / max(1.0, actor.max_hp)
    cast_n = int(getattr(actor, "ai_cast_count", 0))
    burnout = float(getattr(actor, "domain_burnout", 0.0))

    if actor.preset == GOJO_PRESET:
        # Post-Domain CT Burnout: cannot cast Limitless CT; fight with Black Flash CQC!
        if burnout > 0.0:
            return "black_flash"
        # Canonical Chapter 234: Gojo prioritizes Maximum Output Lapse Blue to burst down Agito!
        if getattr(target, "preset", "") == AGITO_PRESET:
            return "lapse_blue"
        if cast_n == 0:
            return "lapse_blue"
        if cast_n == 1:
            return "reversal_red"
        if cast_n == 2 and not getattr(actor, "domain_clashed", False):
            return "unlimited_void"
        if hp_ratio < 0.58 and cast_n % 4 == 0:
            return "unlimited_purple"
        if cast_n % 3 == 1:
            return "black_flash"
        return ("lapse_blue", "reversal_red", "unlimited_void")[cast_n % 3]

    if actor.preset == SUKUNA_PRESET:
        # Post-Domain CT Burnout: cannot cast Shrine/Cleave/Fuga; alternate Domain Amplification & Black Flash CQC!
        if burnout > 0.0:
            return "black_flash" if cast_n % 2 == 1 else "domain_amplification"
        if cast_n == 0:
            return "dismantle"
        if cast_n == 1:
            return "malevolent_shrine"
        # Endgame Climax (<42% HP): summon Mahoraga
        if hp_ratio < 0.42 and not getattr(actor, "_mahoraga_summoned", False):
            return "summon_mahoraga"
        # Endgame Climax (<36% HP): summon Merged Beast Agito
        if hp_ratio < 0.36 and not getattr(actor, "_agito_summoned", False):
            return "summon_agito"
        # Finale (<28% HP or World Slash unlocked): weave World-Cutting Slash every 3rd cast
        if (hp_ratio < 0.28 or getattr(actor, "_world_slash_unlocked", False)) and cast_n % 3 == 0:
            return "world_cutting_slash"
        # Canonical Sukuna Black Flash CQC woven into rotation
        if cast_n % 4 == 2:
            return "black_flash"
        return ("domain_amplification", "dismantle", "cleave", "fuga_flame", "malevolent_shrine")[cast_n % 5]

    if actor.preset == AGITO_PRESET:
        # Round Deer RCT support every 2nd turn or when wounded
        if hp_ratio < 0.75 or cast_n % 2 == 1:
            return "agito_deer_rct"
        return "agito_nue_lightning" if cast_n % 4 == 0 else "agito_serpent_lash"

    return None


def _shinjuku_on_cast(game, attacker, target, skill_name: str, base_dmg: float) -> tuple[float, str]:
    """Balanced canonical Shinjuku 3v1 combat rules."""
    msg = ""

    # -1) Canonical Sukuna 'Bearing the Burden of Adaptation': before Mahoraga is summoned,
    #     hits absorbed by Sukuna (when not using Domain Amplification) pre-spin Mahoraga's wheel!
    if target.preset == SUKUNA_PRESET and not getattr(target, "_mahoraga_summoned", False):
        if getattr(target, "ai_pending_skill", "") != "domain_amplification":
            _, dtype, *_ = boss_ai.SKILL_DAMAGE_PROFILE.get(skill_name, (40.0, "impact", "blast", 5.0, 1.0))
            burden = getattr(target, "_burden_stacks", None)
            if burden is None:
                burden = {}
                target._burden_stacks = burden
            burden[dtype] = min(3, burden.get(dtype, 0) + 1)

    # 0) Black Flash Zone Buff: +25% damage on Gojo's next technique!
    if getattr(attacker, "_black_flash_zone", False):
        base_dmg *= 1.25
        attacker._black_flash_zone = False

    # 1) Gojo's Passive Infinity Barrier: -80% unless pierced by DA / Shrine / Mahoraga / World Slash
    if target.preset == GOJO_PRESET:
        # Canon JJK: ONLY Domain Amplification, Malevolent Shrine sure-hit, Mahoraga adaptation,
        # World-Cutting Slash, OR hitting Gojo while his Limitless is in Post-Domain CT Burnout pierces Infinity!
        gojo_burned_out = float(getattr(target, "domain_burnout", 0.0)) > 0.0
        pierces_infinity = gojo_burned_out or skill_name in (
            "domain_amplification",
            "malevolent_shrine",
            "world_cutting_slash",
        ) or getattr(attacker, "preset", "") == "mahoraga"
        if not pierces_infinity:
            base_dmg *= 0.42
            msg = "INFINITY BARRIER! NON-PIERCING ATTACK NEGATED"

    # 2) Canonical Chapter 234: Maximum Output Lapse Blue deals 3.2x burst to Agito!
    if attacker.preset == GOJO_PRESET and target.preset == AGITO_PRESET and skill_name == "lapse_blue":
        base_dmg *= 3.2
        msg = "MAXIMUM OUTPUT: LAPSE BLUE! 五条悟最大输出「苍」直击嵌合兽·颚吐！"

    # 3) Domain Clash: Unlimited Void vs Malevolent Shrine
    if skill_name in ("unlimited_void", "malevolent_shrine"):
        if getattr(target, "preset", "") in (GOJO_PRESET, SUKUNA_PRESET):
            attacker.domain_clashed = True
            target.domain_clashed = True
            if skill_name == "unlimited_void":
                msg = "DOMAIN CLASH! UNLIMITED VOID HIT 0.01s FASTER!"
            else:
                msg = "DOMAIN CLASH! MALEVOLENT SHRINE SHATTERED THE BARRIER!"

    # 4) Canonical Black Flash (BOTH Gojo AND Sukuna!) -> RCT Output Recovery + 120% Zone + Burnout Cut
    if skill_name == "black_flash" and attacker.preset in (GOJO_PRESET, SUKUNA_PRESET):
        heal_amt = 55.0 if attacker.preset == GOJO_PRESET else 65.0
        heal = min(attacker.max_hp - attacker.hp, heal_amt)
        attacker.hp += heal
        attacker._black_flash_zone = True
        bo = float(getattr(attacker, "domain_burnout", 0.0))
        if bo > 0.0:
            attacker.domain_burnout = max(0.0, bo - 2.5)
        who = "GOJO" if attacker.preset == GOJO_PRESET else "SUKUNA"
        msg = f"BLACK FLASH! {who} 120% ZONE +{heal:.0f} HP!"

    # 5) Gojo's Unlimited Hollow Purple -> massive spherical erasure + hits ALL hostile shikigami
    if attacker.preset == GOJO_PRESET and skill_name == "unlimited_purple":
        tx, ty, tz = boss_ai._actor_pos(target)
        scene_destruction.queue_wave(game, "erase", (tx, ty, tz), 15.0, strength=1.90, speed=26.0)
        for other in list(game.roster.actors.values()):
            if other is not attacker and other is not target and other.alive:
                if boss_ai.are_factions_hostile(attacker.faction, other.faction):
                    aoe_dmg = 240.0 if other.preset == AGITO_PRESET else 125.0
                    if hasattr(other, "apply_damage"):
                        other.apply_damage(aoe_dmg, poise_damage=130.0)
                    else:
                        other.hp = max(0.0, other.hp - aoe_dmg)
                        if other.hp <= 1e-6:
                            other.dead = True
        msg = "UNLIMITED HOLLOW PURPLE! 无限制虚式「茈」引爆新宿！"

    # 6) Sukuna's Ten Shadows -> Summon Mahoraga (<70% HP) inheriting Sukuna's pre-spun adaptation burden!
    if attacker.preset == SUKUNA_PRESET and skill_name == "summon_mahoraga" and not getattr(attacker, "_mahoraga_summoned", False):
        attacker._mahoraga_summoned = True
        ax, az = attacker.anchor
        sp = world_runtime.basic_spawn(
            "mahoraga",
            anchor=(ax + 6.0, az + 4.0),
            hp=1150.0,
            faction=attacker.faction,
            identifier=f"mahoraga-shadow-{attacker.identifier[:8]}",
        )
        maho = game.roster._create_dynamic_actor(sp)
        if maho is not None:
            game.roster._apply_spawn_stats(maho, sp)
            inherited = getattr(attacker, "_burden_stacks", {}) or {}
            for dkey, st in inherited.items():
                maho.adaptation_stacks[dkey] = max(maho.adaptation_stacks.get(dkey, 0), int(st))
                maho.adaptation_wheel_angle += math.pi * 0.25 * int(st)
            game.roster.actors[maho.identifier] = maho
            msg = "TEN SHADOWS! 宿傩继承法轮适应进度，召唤「八握剑异戒神将·魔虚罗」入场！"

    # 7) Sukuna's Ten Shadows -> Summon Merged Beast Agito (<55% HP) for 3v1!
    if attacker.preset == SUKUNA_PRESET and skill_name == "summon_agito" and not getattr(attacker, "_agito_summoned", False):
        attacker._agito_summoned = True
        ax, az = attacker.anchor
        sp = world_runtime.basic_spawn(
            AGITO_PRESET,
            anchor=(ax - 6.0, az + 4.5),
            hp=720.0,
            faction=attacker.faction,
            identifier=f"agito-shadow-{attacker.identifier[:8]}",
        )
        agito = game.roster._create_dynamic_actor(sp)
        if agito is not None:
            game.roster._apply_spawn_stats(agito, sp)
            game.roster.actors[agito.identifier] = agito
            msg = "TEN SHADOWS! 宿傩融合四影召唤「嵌合兽·颚吐」组成 3v1！"

    # 8) Agito's Round Deer RCT: regenerates self (+55 HP) & heals wounded Sukuna/Mahoraga (+45 HP)!
    if attacker.preset == AGITO_PRESET and skill_name == "agito_deer_rct":
        self_heal = min(attacker.max_hp - attacker.hp, 55.0)
        attacker.hp += self_heal
        allies = [
            a for a in game.roster.actors.values()
            if a is not attacker and a.alive and not boss_ai.are_factions_hostile(attacker.faction, a.faction)
        ]
        if allies:
            wounded = min(allies, key=lambda a: a.hp / max(1.0, a.max_hp))
            ally_heal = min(wounded.max_hp - wounded.hp, 45.0)
            wounded.hp += ally_heal
            msg = f"ROUND DEER RCT! 颚吐反转术式自愈 +{self_heal:.0f} 并为 {wounded.preset.upper()} 回复 +{ally_heal:.0f} HP！"
        else:
            msg = f"ROUND DEER RCT! 颚吐高速再生 +{self_heal:.0f} HP！"

    # 9) Sukuna's World-Cutting Slash
    if attacker.preset == SUKUNA_PRESET and skill_name == "world_cutting_slash":
        tx, ty, tz = boss_ai._actor_pos(target)
        scene_destruction.queue_wave(game, "erase", (tx, ty, tz), 13.5, strength=1.85, speed=28.0)
        msg = "WORLD-CUTTING SLASH! 宿傩拓展术式对象「世界斩」斩断空间！"

    return base_dmg, msg


def register_shinjuku_bosses():
    """Register Gojo Satoru, Ryomen Sukuna & Merged Beast Agito into the universal engine."""
    setattr(world_boss, f"add_{GOJO_PRESET}", add_gojo_satoru)
    setattr(world_boss, f"add_{SUKUNA_PRESET}", add_ryomen_sukuna)
    setattr(world_boss, f"add_{AGITO_PRESET}", add_merged_beast_agito)
    world_runtime.register_boss_preset(GOJO_PRESET, 1800.0)
    world_runtime.register_boss_preset(SUKUNA_PRESET, 1850.0)
    world_runtime.register_boss_preset(AGITO_PRESET, 720.0)
    boss_ai.ARCHETYPE_PROFILES["gojo_satoru"] = GOJO_AI_PROFILE
    boss_ai.ARCHETYPE_PROFILES["ryomen_sukuna"] = SUKUNA_AI_PROFILE
    boss_ai.ARCHETYPE_PROFILES["merged_beast_agito"] = AGITO_AI_PROFILE
    boss_ai.PRESET_DEFAULT_ARCHETYPE[GOJO_PRESET] = "gojo_satoru"
    boss_ai.PRESET_DEFAULT_ARCHETYPE[SUKUNA_PRESET] = "ryomen_sukuna"
    boss_ai.PRESET_DEFAULT_ARCHETYPE[AGITO_PRESET] = "merged_beast_agito"
    boss_ai.SKILL_DAMAGE_PROFILE.update(SHINJUKU_SKILLS)
    for preset in (GOJO_PRESET, SUKUNA_PRESET, AGITO_PRESET):
        boss_ai.CUSTOM_SKILL_PICKERS[preset] = _shinjuku_pick_skill
        boss_ai.CUSTOM_CAST_HOOKS[preset] = _shinjuku_on_cast
