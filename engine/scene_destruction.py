"""Bounded environment destruction shared by spatial effects."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


PROTECTED_PARTS = frozenset(
    {"ground", "water", "river", "road", "path", "arena-floor"}
)
MAX_ACTIVE_CHUNKS = 6
MAX_INDICES_PER_CAST = 260
MAX_CELL_SCAN_SPAN = 3


@dataclass
class DebrisChunk:
    indices: np.ndarray
    velocities: np.ndarray
    remaining: float
    mode: str
    anchor: tuple[float, float, float]


def _ensure_state(game):
    if not hasattr(game, "debris_chunks"):
        game.debris_chunks = []
    if not hasattr(game, "erased_env_indexes"):
        game.erased_env_indexes = set()
    if getattr(game, "_destruction_claimed", None) is None:
        game._destruction_claimed = np.zeros(
            len(game.rasterizer.positions),
            dtype=np.bool_,
        )
    if getattr(game, "_destructible_env_mask", None) is None:
        mask = np.ones(len(game.world.entity.glyphs), dtype=np.bool_)
        for index, glyph in enumerate(game.world.entity.glyphs):
            if glyph.part in PROTECTED_PARTS:
                mask[index] = False
        for actor in game.roster.base_actors.values():
            indexes = np.asarray(actor.glyph_indexes, dtype=np.intp)
            indexes = indexes[indexes < len(mask)]
            mask[indexes] = False
        game._destructible_env_mask = mask
    state_length = len(game._destruction_claimed)
    if state_length < len(game.rasterizer.positions):
        game._destruction_claimed = np.pad(
            game._destruction_claimed,
            (0, len(game.rasterizer.positions) - state_length),
        )


def _query(game, center, radius):
    _ensure_state(game)
    if not game.slash_system.environment_cells:
        return np.empty(0, dtype=np.intp)
    cell_size = game.slash_system.environment_cell_size
    cell = game.slash_system._environment_cell(center)
    span = min(MAX_CELL_SCAN_SPAN, max(1, int(math.ceil(radius / cell_size))))
    candidates = []
    for dx in range(-span, span + 1):
        for dy in range(-span, span + 1):
            for dz in range(-span, span + 1):
                candidates.extend(
                    game.slash_system.environment_cells.get(
                        (cell[0] + dx, cell[1] + dy, cell[2] + dz),
                        (),
                    )
                )
    if not candidates:
        return np.empty(0, dtype=np.intp)
    indexes = np.unique(np.asarray(candidates, dtype=np.intp))
    mask = game._destructible_env_mask
    indexes = indexes[indexes < min(len(mask), len(game.rasterizer.positions))]
    indexes = indexes[
        mask[indexes]
        & game.rasterizer.active[indexes]
        & ~game._destruction_claimed[indexes]
    ]
    if not len(indexes):
        return indexes
    positions = (
        game.rasterizer.positions[indexes]
        + game.rasterizer.offsets[indexes]
    )
    distances = np.linalg.norm(
        positions - np.asarray(center, dtype=np.float32),
        axis=1,
    )
    indexes = indexes[distances <= float(radius)]
    return indexes[:MAX_INDICES_PER_CAST]


def _push(game, chunk):
    if len(game.debris_chunks) >= MAX_ACTIVE_CHUNKS:
        game.debris_chunks.pop(0)
    game.debris_chunks.append(chunk)


def destroy(game, mode, center, radius, *, strength=1.0):
    """Move or erase nearby authored environment vectors."""
    if game.rasterizer is None:
        return 0
    hits = _query(game, center, radius)
    if not len(hits):
        return 0
    game._destruction_claimed[hits] = True
    game.slash_system.claimed[hits] = True
    points = (
        game.rasterizer.positions[hits]
        + game.rasterizer.offsets[hits]
    )
    delta = points - np.asarray(center, dtype=np.float32)
    distance = np.maximum(0.25, np.linalg.norm(delta, axis=1, keepdims=True))
    direction = delta / distance

    if mode == "erase":
        inner = distance[:, 0] <= float(radius) * 0.72
        erased = hits[inner]
        game.rasterizer.active[erased] = False
        game.erased_env_indexes.update(int(index) for index in erased)
        rim = hits[~inner]
        if len(rim):
            velocities = direction[~inner] * (9.0 * strength)
            velocities[:, 1] += 4.5
            _push(
                game,
                DebrisChunk(
                    rim,
                    velocities.astype(np.float32),
                    1.6,
                    "blast",
                    tuple(map(float, center)),
                ),
            )
        return len(hits)

    if mode == "blast":
        velocities = direction * (11.0 * strength)
        velocities[:, 1] += 6.5 * strength
        duration = 1.8
    elif mode == "uproot":
        tangent = np.stack(
            (-direction[:, 2], np.zeros_like(direction[:, 1]), direction[:, 0]),
            axis=1,
        )
        velocities = (-direction * 3.5 + tangent * 8.5) * strength
        velocities[:, 1] += 5.5
        duration = 2.0
    elif mode == "shred":
        normal = np.asarray((0.6, 0.7, 0.38), dtype=np.float32)
        side = np.where(delta @ normal >= 0.0, 1.0, -1.0)[:, None]
        velocities = side * normal[None, :] * (5.5 * strength)
        velocities[:, 1] -= 2.5
        duration = 1.3
    else:
        game._destruction_claimed[hits] = False
        game.slash_system.claimed[hits] = False
        return 0
    _push(
        game,
        DebrisChunk(
            hits,
            velocities.astype(np.float32),
            duration,
            mode,
            tuple(map(float, center)),
        ),
    )
    return len(hits)


def update(game, dt):
    if game.rasterizer is None or not game.debris_chunks:
        return
    kept = []
    for chunk in game.debris_chunks:
        chunk.remaining = max(0.0, chunk.remaining - dt)
        if chunk.mode == "uproot" and chunk.remaining > 0.4:
            points = (
                game.rasterizer.positions[chunk.indices]
                + game.rasterizer.offsets[chunk.indices]
            )
            delta = np.asarray(chunk.anchor, dtype=np.float32)[None, :] - points
            tangent = np.stack(
                (-delta[:, 2], np.zeros_like(delta[:, 1]), delta[:, 0]),
                axis=1,
            )
            chunk.velocities += (delta * 1.4 + tangent * 2.2) * dt
        else:
            chunk.velocities[:, 1] -= 15.0 * dt
        game.rasterizer.offsets[chunk.indices] += chunk.velocities * dt
        chunk.velocities *= math.exp(-1.2 * dt)
        if chunk.remaining > 0.0:
            kept.append(chunk)
    game.debris_chunks = kept


def reset(game):
    if game.rasterizer is None:
        return
    _ensure_state(game)
    touched = np.flatnonzero(game._destruction_claimed)
    if len(touched):
        game.rasterizer.offsets[touched] = 0.0
        game.slash_system.claimed[touched] = False
    erased = np.asarray(sorted(game.erased_env_indexes), dtype=np.intp)
    if len(erased):
        game.rasterizer.active[erased] = True
    game._destruction_claimed[:] = False
    game.erased_env_indexes.clear()
    game.debris_chunks.clear()
