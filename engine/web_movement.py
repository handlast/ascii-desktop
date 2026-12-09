"""Swept player movement for the Three.js vector arena.

Game colliders still own arena bounds and intact structures. The vector stream
can protrude beyond those coarse colliders (and keep pieces after a breach), so
we also sweep the player's volume against the very same active vector boxes.
"""

from __future__ import annotations

import math

import numpy as np


_CLEARANCE = 0.025
_MAX_ESCAPE = 2.75


class PlayerSweep:
    def __init__(self, game, actor, solid, half_sizes, body_radius):
        self.game = game
        self.solid = solid
        self.half_sizes = half_sizes
        self.radius = body_radius
        self.feet = float(actor.base_y)
        self.head = self.feet + max(3.4 * float(actor.size), 2.0 * float(actor.center_height))

    def _nearby_boxes(self, start, end):
        raster = self.game.rasterizer
        slash = self.game.slash_system
        if raster is None or not len(self.solid):
            return np.empty((0, 3)), np.empty(0)
        # The engine already indexes authored centers in 4 m cubic cells.
        # Claimed vectors can travel outside their original bucket. Include
        # their current centers even after a chunk settles and leaves the
        # active debris list. Disabled/unrendered vectors never block.
        cell = slash.environment_cell_size
        pad = float(self.half_sizes.max()) + self.radius
        low = (min(start[0], end[0]) - pad, self.feet - pad, min(start[1], end[1]) - pad)
        high = (max(start[0], end[0]) + pad, self.head + pad, max(start[1], end[1]) + pad)
        ranges = [range(math.floor(a / cell), math.floor(b / cell) + 1) for a, b in zip(low, high)]
        bucket = slash.environment_cells
        indexes = np.fromiter(
            (i for x in ranges[0] for y in ranges[1] for z in ranges[2]
             for i in bucket.get((x, y, z), ())),
            dtype=np.intp,
        )
        claimed = np.flatnonzero(slash.claimed[:len(self.solid)])
        if len(claimed):
            # No deduplication needed: duplicates do not change the first
            # collision, and sorting would add work to every command.
            indexes = np.concatenate((indexes, claimed))
        indexes = indexes[self.solid[indexes] & raster.active[indexes]]
        centers = raster.positions[indexes] + raster.offsets[indexes]
        half = self.half_sizes[indexes]
        # Same near-ground vertical flattening as the vector box shader.
        half_y = np.where((centers[:, 1] > -0.35) & (centers[:, 1] < 0.45), half * 0.28, half)
        hits_height = ((centers[:, 1] + half_y > self.feet + _CLEARANCE)
                       & (centers[:, 1] - half_y < self.head))
        return centers[hits_height], half[hits_height] + self.radius

    def _vector_limit(self, start, end):
        centers, half = self._nearby_boxes(start, end)
        if not len(centers):
            return 1.0
        delta = (end[0] - start[0], end[1] - start[1])
        lower, upper = -np.inf, np.inf
        # Minkowski expand each box by the radius of the player's footprint,
        # then solve exact segment-vs-box slab intervals in the XZ plane.
        for coord, origin, d in ((centers[:, 0], start[0], delta[0]),
                                 (centers[:, 2], start[1], delta[1])):
            near, far = coord - half - origin, coord + half - origin
            if abs(d) < 1e-9:
                inside = (near < 0.0) & (far > 0.0)
                lower = np.maximum(lower, np.where(inside, -np.inf, np.inf))
            else:
                u0, u1 = near / d, far / d
                lower = np.maximum(lower, np.minimum(u0, u1))
                upper = np.minimum(upper, np.maximum(u0, u1))
        hits = (upper > 0.0) & (lower < 1.0) & (lower < upper)
        distance = math.hypot(*delta)
        initial = hits & (lower < 0.0)
        if initial.any():
            # Nearby cubes can overlap one another along a seam. Escape
            # toward the nearest side of their union (not toward each
            # cube's individual closest side), without ignoring any *new*
            # obstacle. A blink must clear the old overlap locally, not
            # tunnel a long distance just because it started inside.
            x = centers[initial, 0] - start[0]
            z = centers[initial, 2] - start[1]
            h = half[initial]
            sides = (h - x).max(), (h + x).max(), (h - z).max(), (h + z).max()
            toward = (-delta[0], delta[0], -delta[1], delta[1])
            closest = min(sides)
            backing_out = any(d > 1e-9 and face <= closest + 1e-6
                              for d, face in zip(toward, sides))
            escape_distance = float(upper[initial].max()) * distance
            if backing_out and (distance <= 0.5 or escape_distance <= _MAX_ESCAPE):
                hits &= ~initial
        if not hits.any():
            return 1.0
        first = float(lower[hits].min())
        return max(0.0, first - _CLEARANCE / distance)

    def _clip(self, start, end):
        dx, dz = end[0] - start[0], end[1] - start[1]
        distance = math.hypot(dx, dz)
        if distance < 1e-7:
            return start, False
        limit = self._vector_limit(start, end)
        collision = self.game.collision
        if collision is not None and limit > 0.0:
            # Keep authored collision semantics (water, arena, intact boxes
            # and their holes). A short sweep also preserves rooftop support
            # conventions. Thin vector walls use the exact test above.
            steps = max(1, math.ceil(distance * limit / 0.42))
            prev = 0.0
            for step in range(1, steps + 1):
                t = limit * step / steps
                if collision.blocked_3d(start[0] + dx * t, self.feet, start[1] + dz * t):
                    for _ in range(8):
                        mid = (prev + t) * 0.5
                        if collision.blocked_3d(start[0] + dx * mid, self.feet, start[1] + dz * mid):
                            t = mid
                        else:
                            prev = mid
                    limit = max(0.0, prev - _CLEARANCE / distance)
                    break
                prev = t
        return (start[0] + dx * limit, start[1] + dz * limit), limit < 1.0

    def resolve(self, start, end, *, slide=False):
        landing, blocked = self._clip(start, end)
        if blocked and slide:
            # Retain ordinary wall-slide without nudging a blink sideways.
            x_only, _ = self._clip(landing, (end[0], landing[1]))
            z_only, _ = self._clip(landing, (landing[0], end[1]))
            landing = min((x_only, z_only, landing), key=lambda pos: math.dist(pos, end))
        return landing, blocked
