"""Orbit camera and perspective projection for character-cell rendering.

The eye/target/up and perspective conventions are adapted from raylib's
public Camera3D math (Zlib license):
https://github.com/raysan5/raylib/blob/c7cb7fb311df9c78b7bb2c08161469919cfc8cc7/src/raymath.h
The implementation here is a Python character-cell adaptation, not raylib code.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class OrbitCamera:
    target: tuple[float, float, float] = (0.0, 0.0, 0.0)
    yaw: float = 0.0
    pitch: float = 0.18
    distance: float = 120.0
    fov_y: float = math.radians(45.0)
    near: float = 0.1
    far: float = 2000.0
    min_distance: float = 8.0
    max_distance: float = 1200.0
    up: tuple[float, float, float] = (0.0, 1.0, 0.0)

    def __post_init__(self):
        if not 0 < self.fov_y < math.pi:
            raise ValueError("fov_y 必须在 (0, pi) 内")
        if not 0 < self.near < self.far:
            raise ValueError("near/far 必须满足 0 < near < far")
        if self.min_distance <= 0 or self.max_distance < self.min_distance:
            raise ValueError("相机距离范围非法")
        self.distance = _clamp(
            float(self.distance),
            self.min_distance,
            self.max_distance,
        )
        self.pitch = _clamp(float(self.pitch), -1.45, 1.45)

    @property
    def eye(self):
        horizontal = math.cos(self.pitch) * self.distance
        return (
            self.target[0] + math.sin(self.yaw) * horizontal,
            self.target[1] + math.sin(self.pitch) * self.distance,
            self.target[2] + math.cos(self.yaw) * horizontal,
        )

    def basis(self):
        eye = self.eye
        forward = _normalize(_sub(self.target, eye))
        if abs(_dot(forward, _normalize(self.up))) > 0.999:
            raise ValueError("相机朝向与 up 向量共线")
        right = _normalize(_cross(forward, self.up))
        camera_up = _normalize(_cross(right, forward))
        return eye, forward, right, camera_up

    def orbit(self, delta_yaw, delta_pitch):
        self.yaw = (self.yaw + float(delta_yaw)) % math.tau
        self.pitch = _clamp(
            self.pitch + float(delta_pitch),
            -1.45,
            1.45,
        )

    def zoom(self, delta):
        self.distance = _clamp(
            self.distance * math.exp(-float(delta) * 0.12),
            self.min_distance,
            self.max_distance,
        )

    def projector(self, columns, rows, cell_aspect):
        """Build the per-frame view transform once for many glyph points."""
        eye, forward, right, camera_up = self.basis()
        eye_x, eye_y, eye_z = eye
        forward_x, forward_y, forward_z = forward
        right_x, right_y, right_z = right
        up_x, up_y, up_z = camera_up
        focal_columns = (
            rows * cell_aspect
            / (2.0 * math.tan(self.fov_y * 0.5))
        )
        half_columns = columns * 0.5
        half_rows = rows * 0.5
        near, far = self.near, self.far

        def project(point):
            relative_x = point[0] - eye_x
            relative_y = point[1] - eye_y
            relative_z = point[2] - eye_z
            camera_x = (
                right_x * relative_x
                + right_y * relative_y
                + right_z * relative_z
            )
            camera_y = (
                up_x * relative_x
                + up_y * relative_y
                + up_z * relative_z
            )
            distance = (
                forward_x * relative_x
                + forward_y * relative_y
                + forward_z * relative_z
            )
            if distance < near or distance > far:
                return None
            return (
                half_columns + camera_x / distance * focal_columns,
                half_rows - camera_y / distance * focal_columns / cell_aspect,
                -distance,
            )

        return project

    def project(self, point, columns, rows, cell_aspect):
        return self.projector(columns, rows, cell_aspect)(point)

    def snapshot(self):
        return {
            "target": [round(value, 5) for value in self.target],
            "eye": [round(value, 5) for value in self.eye],
            "yaw_degrees": round(math.degrees(self.yaw), 3),
            "pitch_degrees": round(math.degrees(self.pitch), 3),
            "distance": round(self.distance, 5),
            "fov_y_degrees": round(math.degrees(self.fov_y), 5),
            "near": self.near,
            "far": self.far,
        }


def _dot(left, right):
    return sum(a * b for a, b in zip(left, right))


def _sub(left, right):
    return tuple(a - b for a, b in zip(left, right))


def _cross(left, right):
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def _normalize(vector):
    length = math.sqrt(_dot(vector, vector))
    if length <= 1e-12:
        raise ValueError("向量长度不能为零")
    return tuple(value / length for value in vector)


def _clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))
