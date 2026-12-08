"""Native batched backend for character-vector scenes.

The source of truth remains :mod:`glyph_vectors`: every GPU instance points
back to one ``GlyphVector`` and one entity. The backend changes projection and
cell selection, not model or ASCAI semantics.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import median
from time import perf_counter

from PIL import Image, ImageDraw, ImageFont

import glyph_vectors
import visual_director

try:
    import moderngl
    import numpy as np
except ImportError as error:  # pragma: no cover - environment-dependent
    moderngl = None
    np = None
    _IMPORT_ERROR = error
else:
    _IMPORT_ERROR = None


CELL_SIZE = (6, 12)
MAX_ENTITIES = 16
MAX_BONES = 32
MAX_GLYPHS = 64


CELL_VERTEX_SHADER = """
#version 330

in vec3 in_position;
in vec3 in_normal;
in float in_glyph;
in vec4 in_color;
in vec2 in_bone_ids;
in vec2 in_bone_weights;
in float in_entity;
in vec2 in_splat_offset;
in float in_splat_bias;
in float in_source_index;
in float in_component;
in float in_inkable;

uniform mat4 u_bones[32];
uniform mat4 u_entities[16];
uniform mat4 u_entity_rotations[16];
uniform vec3 u_light;
uniform vec2 u_cell_grid;
uniform vec2 u_cell_size;
uniform int u_perspective;

out vec4 v_color;
flat out float v_glyph;
flat out float v_source_index;
flat out float v_entity;
flat out float v_world_z;
flat out float v_component;
flat out float v_inkable;

void main() {
    vec4 local_position = vec4(in_position, 1.0);
    vec3 local_normal = in_normal;
    float weight_sum = in_bone_weights.x + in_bone_weights.y;
    if (weight_sum > 0.0001) {
        int bone0 = int(in_bone_ids.x + 0.5);
        int bone1 = int(in_bone_ids.y + 0.5);
        vec4 skinned0 = u_bones[bone0] * local_position;
        vec4 skinned1 = u_bones[bone1] * local_position;
        local_position.xyz =
            skinned0.xyz * in_bone_weights.x +
            skinned1.xyz * in_bone_weights.y;
        local_normal = normalize(
            mat3(u_bones[bone0]) * in_normal * in_bone_weights.x +
            mat3(u_bones[bone1]) * in_normal * in_bone_weights.y
        );
    }

    int entity = int(in_entity + 0.5);
    vec4 screen = u_entities[entity] * local_position;
    vec3 view_position = screen.xyz / max(abs(screen.w), 0.000001);
    vec2 cell_coord = view_position.xy / u_cell_size + in_splat_offset;
    vec2 cell_center = floor(cell_coord + 0.5) + 0.5;
    vec2 ndc = cell_center / u_cell_grid * 2.0 - 1.0;
    // Keep the full model-depth range in the 24-bit depth buffer. Smaller
    // OpenGL depth means nearer, matching glyph_vectors' z-buffer.
    float depth = u_perspective == 1
        ? clamp(
            view_position.z * 0.5 + 0.5
            - in_entity * 0.00001,
            0.01,
            0.99
        )
        : clamp(
            0.70 - screen.z * 0.005
            - in_entity * 0.00001
            + in_splat_bias * 0.005,
            0.01,
            0.99
        );
    gl_Position = vec4(ndc.x, -ndc.y, depth, 1.0);
    gl_PointSize = 1.0;

    vec3 world_normal =
        normalize(mat3(u_entity_rotations[entity]) * local_normal);
    float lambert = max(dot(world_normal, normalize(u_light)), 0.0);
    vec3 shaded = clamp(in_color.rgb * (0.76 + 0.24 * lambert), 0.0, 1.0);

    v_color = vec4(shaded, in_color.a);
    v_glyph = in_glyph;
    v_source_index = in_source_index;
    v_entity = in_entity;
    v_world_z = (
        u_perspective == 1 ? -screen.w : screen.z
    ) - in_splat_bias;
    v_component = in_component;
    v_inkable = in_inkable;
}
"""


CELL_FRAGMENT_SHADER = """
#version 330

in vec4 v_color;
flat in float v_glyph;
flat in float v_source_index;
flat in float v_entity;
flat in float v_world_z;
flat in float v_component;
flat in float v_inkable;

layout(location=0) out vec4 cell_color;
layout(location=1) out vec4 cell_meta;
layout(location=2) out vec4 cell_component;

void main() {
    cell_color = v_color;
    cell_meta = vec4(v_glyph, v_source_index, v_entity, v_world_z);
    cell_component = vec4(v_component, v_inkable, 0.0, 0.0);
}
"""


PRESENT_VERTEX_SHADER = """
#version 330

in vec2 in_quad;
out vec2 v_grid_uv;

void main() {
    vec2 ndc = in_quad * 2.0 - 1.0;
    gl_Position = vec4(ndc.x, ndc.y, 0.0, 1.0);
    v_grid_uv = in_quad;
}
"""


PRESENT_FRAGMENT_SHADER = """
#version 330

uniform sampler2D u_cell_color;
uniform sampler2D u_cell_meta;
uniform sampler2DArray u_atlas;
uniform vec2 u_cell_grid;

in vec2 v_grid_uv;
out vec4 out_color;

void main() {
    vec2 scaled = v_grid_uv * u_cell_grid;
    ivec2 cell = min(ivec2(floor(scaled)), ivec2(u_cell_grid) - 1);
    vec4 color = texelFetch(u_cell_color, cell, 0);
    if (color.a <= 0.001) {
        discard;
    }
    float glyph = texelFetch(u_cell_meta, cell, 0).r;
    vec2 atlas_uv = fract(scaled);
    float mask = texture(u_atlas, vec3(atlas_uv, glyph)).a;
    if (mask < 0.04) {
        discard;
    }
    out_color = vec4(color.rgb, color.a * mask);
}
"""


DETAIL_REPAIR_FRAGMENT_SHADER = """
#version 330

uniform sampler2D u_cell_color;
uniform sampler2D u_cell_meta;
uniform sampler2D u_cell_component;
uniform ivec2 u_cell_grid;
uniform int u_ink_pass;
uniform float u_ink_glyphs[64];

layout(location=0) out vec4 out_color;
layout(location=1) out vec4 out_meta;
layout(location=2) out vec4 out_component;

void main() {
    ivec2 cell = ivec2(gl_FragCoord.xy);
    vec4 color = texelFetch(u_cell_color, cell, 0);
    vec4 meta = texelFetch(u_cell_meta, cell, 0);
    vec4 component = texelFetch(u_cell_component, cell, 0);
    if (u_ink_pass == 0 && color.a > 0.001) {
        out_color = color;
        out_meta = meta;
        out_component = component;
        return;
    }

    int neighbors = 0;
    float nearest_z = -1.0e20;
    vec4 repair_color = vec4(0.0);
    vec4 repair_meta = vec4(0.0);
    vec4 repair_component = vec4(0.0);
    for (int dy = -1; dy <= 1; ++dy) {
        for (int dx = -1; dx <= 1; ++dx) {
            if (dx == 0 && dy == 0) {
                continue;
            }
            ivec2 sample_cell = clamp(
                cell + ivec2(dx, dy),
                ivec2(0),
                u_cell_grid - 1
            );
            vec4 sample_color = texelFetch(u_cell_color, sample_cell, 0);
            if (sample_color.a <= 0.001) {
                continue;
            }
            ++neighbors;
            vec4 sample_meta = texelFetch(u_cell_meta, sample_cell, 0);
            vec4 sample_component = texelFetch(
                u_cell_component,
                sample_cell,
                0
            );
            if (sample_meta.a > nearest_z) {
                nearest_z = sample_meta.a;
                repair_color = sample_color;
                repair_meta = sample_meta;
                repair_component = sample_component;
            }
        }
    }
    if (color.a > 0.001) {
        out_color = color;
        out_meta = meta;
        out_component = component;
        if (u_ink_pass == 1) {
            int same_component = 0;
            for (int dy = -1; dy <= 1; ++dy) {
                for (int dx = -1; dx <= 1; ++dx) {
                    if (dx == 0 && dy == 0) {
                        continue;
                    }
                    ivec2 sample_cell = clamp(
                        cell + ivec2(dx, dy),
                        ivec2(0),
                        u_cell_grid - 1
                    );
                    vec4 sample_component = texelFetch(
                        u_cell_component,
                        sample_cell,
                        0
                    );
                    if (
                        texelFetch(u_cell_color, sample_cell, 0).a > 0.001
                        && abs(sample_component.r - component.r) < 0.5
                    ) {
                        ++same_component;
                    }
                }
            }
            if (same_component >= 5 && component.g > 0.5) {
                out_meta.r = u_ink_glyphs[int(meta.r + 0.5)];
            }
        }
        return;
    }
    if (u_ink_pass == 1) {
        out_color = vec4(0.0);
        out_meta = vec4(0.0);
        out_component = vec4(0.0);
        return;
    }
    int matching_component = 0;
    for (int dy = -1; dy <= 1; ++dy) {
        for (int dx = -1; dx <= 1; ++dx) {
            if (dx == 0 && dy == 0) {
                continue;
            }
            ivec2 sample_cell = clamp(
                cell + ivec2(dx, dy),
                ivec2(0),
                u_cell_grid - 1
            );
            vec4 sample_component = texelFetch(
                u_cell_component,
                sample_cell,
                0
            );
            if (
                texelFetch(u_cell_color, sample_cell, 0).a > 0.001
                && abs(sample_component.r - repair_component.r) < 0.5
            ) {
                ++matching_component;
            }
        }
    }
    if (
        neighbors < 4
        || matching_component < 4
        || repair_component.g <= 0.5
    ) {
        out_color = vec4(0.0);
        out_meta = vec4(0.0);
        out_component = vec4(0.0);
        return;
    }
    out_color = repair_color;
    out_meta = repair_meta;
    if (repair_component.g > 0.5) {
        out_meta.r = u_ink_glyphs[int(repair_meta.r + 0.5)];
    }
    out_component = repair_component;
}
"""


@dataclass(frozen=True)
class GpuCell:
    """One winning source glyph in a character cell."""

    x: int
    y: int
    z: float
    char: str
    color: str
    alpha: int
    glyph_index: int
    atlas_index: int
    source_char: str
    entity_id: str


@dataclass(frozen=True)
class GpuCellBatch:
    """Compact selected-cell arrays for fast live presentation."""

    xs: "np.ndarray"
    ys: "np.ndarray"
    zs: "np.ndarray"
    glyph_indexes: "np.ndarray"
    component_indexes: "np.ndarray"
    source_indexes: "np.ndarray"
    entity_indexes: "np.ndarray"
    colors: "np.ndarray"
    alphas: "np.ndarray"

    def __len__(self) -> int:
        return len(self.xs)


@dataclass(frozen=True)
class GpuFrame:
    """A selected-cell frame with optional image presentation."""

    image: Image.Image | None
    cells: tuple[GpuCell, ...] | None
    elapsed_ms: float
    image_path: Path | None = None
    metadata_path: Path | None = None
    cell_batch: GpuCellBatch | None = None


def _rgb(color: str) -> tuple[float, float, float]:
    return tuple(int(color[index:index + 2], 16) / 255 for index in (1, 3, 5))


def _hex_color(red: float, green: float, blue: float) -> str:
    return "#" + "".join(
        f"{max(0, min(255, round(value * 255))):02x}"
        for value in (red, green, blue)
    )


def _identity() -> "np.ndarray":
    return np.eye(4, dtype="f4")


def _flat_matrices(matrices: "np.ndarray") -> bytes:
    return np.ascontiguousarray(
        matrices.transpose(0, 2, 1),
        dtype="f4",
    ).tobytes()


def _camera_projection(camera, cell_size, columns, rows, cell_aspect):
    eye, forward, right, camera_up = camera.basis()
    forward = np.asarray(forward, dtype="f4")
    right = np.asarray(right, dtype="f4")
    camera_up = np.asarray(camera_up, dtype="f4")
    focal = rows * cell_aspect / (2.0 * math.tan(camera.fov_y * 0.5))
    half_columns = columns * 0.5
    half_rows = rows * 0.5
    cell_width, cell_height = cell_size

    def dot(left, right_values):
        return sum(a * b for a, b in zip(left, right_values))

    eye_right = dot(right, eye)
    eye_up = dot(camera_up, eye)
    eye_forward = dot(forward, eye)
    x_base = focal * right
    y_base = -(focal / cell_aspect) * camera_up
    near, far = camera.near, camera.far
    z_scale = -(far + near) / (far - near)
    z_offset = 2.0 * far * near / (far - near)
    return np.asarray((
        (
            *(cell_width * (x_base[i] + half_columns * forward[i])
              for i in range(3)),
            cell_width * (
                -focal * eye_right + half_columns * -eye_forward
            ),
        ),
        (
            *(cell_height * (y_base[i] + half_rows * forward[i])
              for i in range(3)),
            cell_height * (
                (focal / cell_aspect) * eye_up + half_rows * -eye_forward
            ),
        ),
        (
            *(z_scale * forward[i] for i in range(3)),
            z_scale * -eye_forward + z_offset,
        ),
        (*forward, -eye_forward),
    ), dtype="f4")


def _entity_transform(
    pose: dict,
    cell_size=CELL_SIZE,
    *,
    camera=None,
    columns=None,
    rows=None,
    cell_aspect=None,
) -> tuple["np.ndarray", "np.ndarray"]:
    anchor_x, anchor_y, _anchor_z = pose.get("anchor", (0.0, 0.0, 0.0))
    scale_x, scale_y, scale_z = pose.get("scale", (1.0, 1.0, 1.0))
    rotation = np.asarray(
        glyph_vectors.rotation_matrix(pose.get("rotation", (0.0, 0.0, 0.0))),
        dtype="f4",
    )
    linear = rotation @ np.diag(
        np.asarray((scale_x, scale_y, scale_z), dtype="f4")
    )
    if camera is None:
        entity = _identity()
        cell_x, cell_y = cell_size
        entity[0, :3] = linear[0] * cell_x
        entity[1, :3] = -linear[1] * cell_y / 2.1
        entity[2, :3] = linear[2]
        entity[0, 3] = anchor_x * cell_x
        entity[1, 3] = anchor_y * cell_y
        entity[2, 3] = _anchor_z
    else:
        if columns is None or rows is None or cell_aspect is None:
            raise ValueError("透视渲染需要 columns、rows 和 cell_aspect")
        world = _identity()
        world[:3, :3] = linear
        world[:3, 3] = (anchor_x, anchor_y, _anchor_z)
        entity = _camera_projection(
            camera,
            cell_size,
            columns,
            rows,
            cell_aspect,
        ) @ world
    normal_rotation = _identity()
    normal_rotation[:3, :3] = rotation
    return entity, normal_rotation


def _bone_matrices(bones, pose: dict) -> tuple["np.ndarray", "np.ndarray"]:
    poses, rest_joints = glyph_vectors._prepare_bones(
        bones,
        pose.get("bones", {}),
    )
    matrices = np.repeat(_identity()[None, :, :], MAX_BONES, axis=0)
    for index, bone in enumerate(bones):
        joint, rotation = poses[bone.identifier]
        rotation_array = np.asarray(rotation, dtype="f4")
        matrices[index, :3, :3] = rotation_array
        matrices[index, :3, 3] = (
            np.asarray(joint, dtype="f4") -
            rotation_array @ np.asarray(bone.rest_joint, dtype="f4")
        )
    return matrices[:len(bones)], matrices


class GpuVectorEngine:
    """Reusable GPU renderer for a fixed set of character-vector entities.

    Entities may have different transforms and identifiers. One skeleton is
    supported per prepared scene; all entities that use bones must share the
    same skeleton and bone pose. This covers many copies of one animated
    creature without rebuilding per-copy geometry.
    """

    def __init__(
        self,
        columns: int,
        rows: int,
        *,
        cell_size=CELL_SIZE,
        font_path="C:/Windows/Fonts/consola.ttf",
        light=(0.35, 0.52, 0.78),
        background=(0.027, 0.094, 0.125, 1.0),
        coverage="source",
        temporal_smoothing=0.0,
        glyph_hold_frames=1,
        component_hold_frames=1,
    ):
        if moderngl is None:
            raise RuntimeError("GPU backend requires numpy and moderngl") from _IMPORT_ERROR
        if columns < 8 or rows < 6:
            raise ValueError("画布至少为 8 × 6")
        if coverage not in ("source", "detail"):
            raise ValueError("coverage 必须为 source 或 detail")
        if not 0.0 <= temporal_smoothing < 1.0:
            raise ValueError("temporal_smoothing 必须在 [0, 1) 内")
        if type(glyph_hold_frames) is not int or glyph_hold_frames < 1:
            raise ValueError("glyph_hold_frames 必须为正整数")
        if type(component_hold_frames) is not int or component_hold_frames < 1:
            raise ValueError("component_hold_frames 必须为正整数")
        self.columns = columns
        self.rows = rows
        self.cell_size = tuple(cell_size)
        self.cell_aspect = self.cell_size[1] / self.cell_size[0]
        self.font_path = font_path
        self.light = tuple(light)
        self.background = tuple(background)
        self.coverage = coverage
        self.temporal_smoothing = float(temporal_smoothing)
        self.glyph_hold_frames = glyph_hold_frames
        self.component_hold_frames = component_hold_frames
        self._previous_colors = np.zeros(
            (self.columns * self.rows, 3),
            dtype="f4",
        )
        self._previous_color_valid = np.zeros(
            self.columns * self.rows,
            dtype=bool,
        )
        self._stable_glyphs = np.full(
            self.columns * self.rows,
            -1,
            dtype="i4",
        )
        self._candidate_glyphs = np.full(
            self.columns * self.rows,
            -1,
            dtype="i4",
        )
        self._candidate_counts = np.zeros(
            self.columns * self.rows,
            dtype="u1",
        )
        self._stable_components = np.full(
            self.columns * self.rows,
            -1,
            dtype="i8",
        )
        self._candidate_components = np.full(
            self.columns * self.rows,
            -1,
            dtype="i8",
        )
        self._component_counts = np.zeros(
            self.columns * self.rows,
            dtype="u1",
        )
        self._entities = None
        self._entity_ids = ()
        self._bones = ()
        self._glyph_chars = ()
        self._instance_buffer = None
        self._cell_vao = None
        self._present_vao = None
        self._atlas = None

        self.ctx = moderngl.create_standalone_context(require=330)
        pixel_size = (
            self.columns * self.cell_size[0],
            self.rows * self.cell_size[1],
        )
        self._cell_color = self.ctx.texture(
            (self.columns, self.rows), 4, dtype="f4"
        )
        self._cell_meta = self.ctx.texture(
            (self.columns, self.rows), 4, dtype="f4"
        )
        self._cell_component = self.ctx.texture(
            (self.columns, self.rows), 4, dtype="f4"
        )
        self._cell_depth = self.ctx.depth_texture((self.columns, self.rows))
        self._cell_fbo = self.ctx.framebuffer(
            [self._cell_color, self._cell_meta, self._cell_component],
            self._cell_depth,
        )
        self._color = self.ctx.texture(pixel_size, 4)
        self._depth = self.ctx.depth_texture(pixel_size)
        self._framebuffer = self.ctx.framebuffer([self._color], self._depth)

        self._cell_program = self.ctx.program(
            vertex_shader=CELL_VERTEX_SHADER,
            fragment_shader=CELL_FRAGMENT_SHADER,
        )
        self._cell_program["u_cell_grid"].value = (self.columns, self.rows)
        self._cell_program["u_cell_size"].value = self.cell_size
        self._cell_program["u_perspective"].value = 0
        self._cell_program["u_light"].value = self.light
        self._present_program = self.ctx.program(
            vertex_shader=PRESENT_VERTEX_SHADER,
            fragment_shader=PRESENT_FRAGMENT_SHADER,
        )
        self._present_program["u_cell_color"].value = 0
        self._present_program["u_cell_meta"].value = 1
        self._present_program["u_atlas"].value = 2
        self._present_program["u_cell_grid"].value = (self.columns, self.rows)
        self._quad = self.ctx.buffer(np.asarray(
            ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)),
            dtype="f4",
        ).tobytes())
        self._present_vao = self.ctx.vertex_array(
            self._present_program,
            [(self._quad, "2f", "in_quad")],
        )
        self._repair_textures = []
        self._repair_framebuffers = []
        for _ in range(2):
            repair_color = self.ctx.texture(
                (self.columns, self.rows),
                4,
                dtype="f4",
            )
            repair_meta = self.ctx.texture(
                (self.columns, self.rows),
                4,
                dtype="f4",
            )
            repair_component = self.ctx.texture(
                (self.columns, self.rows),
                4,
                dtype="f4",
            )
            self._repair_textures.append(
                (repair_color, repair_meta, repair_component)
            )
            self._repair_framebuffers.append(
                self.ctx.framebuffer(
                    [repair_color, repair_meta, repair_component]
                )
            )
        self._repair_program = self.ctx.program(
            vertex_shader=PRESENT_VERTEX_SHADER,
            fragment_shader=DETAIL_REPAIR_FRAGMENT_SHADER,
        )
        self._repair_program["u_cell_color"].value = 0
        self._repair_program["u_cell_meta"].value = 1
        self._repair_program["u_cell_component"].value = 2
        self._repair_program["u_cell_grid"].value = (self.columns, self.rows)
        self._repair_program["u_ink_pass"].value = 0
        self._ink_glyphs = np.arange(MAX_GLYPHS, dtype="f4")
        self._repair_program["u_ink_glyphs"].write(
            self._ink_glyphs.tobytes()
        )
        self._repair_vao = self.ctx.vertex_array(
            self._repair_program,
            [(self._quad, "2f", "in_quad")],
        )
        self.ctx.depth_func = "<="
        self.ctx.blend_func = (
            moderngl.SRC_ALPHA,
            moderngl.ONE_MINUS_SRC_ALPHA,
        )

    @property
    def instance_count(self) -> int:
        return self._instance_buffer.size // (22 * 4) if self._instance_buffer else 0

    @property
    def glyph_chars(self) -> tuple[str, ...]:
        return self._glyph_chars

    def _build_atlas(self, characters) -> None:
        unique = tuple(dict.fromkeys(characters))
        tile_width, tile_height = self.cell_size
        layers = np.zeros(
            (len(unique), tile_height, tile_width, 4),
            dtype="u1",
        )
        font = ImageFont.truetype(self.font_path, tile_height)
        indexes = {}
        for index, char in enumerate(unique):
            tile = Image.new("RGBA", self.cell_size)
            ImageDraw.Draw(tile).text(
                (0, tile_height - 2),
                char,
                font=font,
                fill=(255, 255, 255, 255),
                anchor="ls",
            )
            layers[index] = np.asarray(
                tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM),
                dtype="u1",
            )
            indexes[char] = index
        if self._atlas is not None:
            self._atlas.release()
        self._atlas = self.ctx.texture_array(
            (tile_width, tile_height, len(unique)),
            4,
            layers.tobytes(),
        )
        self._atlas.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self._glyph_chars = unique
        return indexes

    def prepare(self, entities) -> None:
        entities = tuple(entities)
        if not entities:
            raise ValueError("至少需要一个字符向量实体")
        if len(entities) > MAX_ENTITIES:
            raise ValueError(f"实体数超过 GPU 上限 {MAX_ENTITIES}")
        identifiers = tuple(entity.identifier for entity in entities)
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("GPU 场景中的实体 ID 必须唯一")
        for entity in entities:
            glyph_vectors._validate_entity(entity)

        skeletons = {entity.bones for entity in entities if entity.bones}
        if len(skeletons) > 1:
            raise ValueError("GPU 后端要求共用同一套骨骼")
        bones = next(iter(skeletons), ())
        if len(bones) > MAX_BONES:
            raise ValueError(f"骨骼数超过 GPU 上限 {MAX_BONES}")

        characters = [
            glyph.char
            for entity in entities
            for glyph in entity.glyphs
        ]
        characters.extend(("░", "▒", "▓"))
        if len(set(characters)) > MAX_GLYPHS:
            raise ValueError(f"字符种类超过 GPU 上限 {MAX_GLYPHS}")
        indexes = self._build_atlas(characters)
        ink_mapping = glyph_vectors.INTERIOR_INK_GLYPHS
        for atlas_index, char in enumerate(self._glyph_chars):
            self._ink_glyphs[atlas_index] = indexes.get(
                ink_mapping.get(char, char),
                indexes["▒"],
            )
        self._repair_program["u_ink_glyphs"].write(
            self._ink_glyphs.tobytes()
        )
        bone_ids = {
            bone.identifier: index
            for index, bone in enumerate(bones)
        }
        chunks = []
        source_glyphs = 0
        next_component = 1.0
        for entity_index, entity in enumerate(entities):
            material_context = visual_director.entity_context(entity)
            radius = 0 if self.coverage == "detail" else entity.splat_radius
            splats = tuple(
                (x, y, 0.01 * (abs(x) + abs(y)))
                for y in range(-radius, radius + 1)
                for x in range(-radius, radius + 1)
            )
            base = np.zeros((len(entity.glyphs), 15), dtype="f4")
            component_ids = glyph_vectors.entity_component_ids(entity)
            inkable = glyph_vectors.entity_component_inkable(entity)
            component_map = {}
            glyph_components = np.empty(len(entity.glyphs), dtype="f4")
            glyph_inkable = np.empty(len(entity.glyphs), dtype="f4")
            for index, glyph in enumerate(entity.glyphs):
                red, green, blue = _rgb(glyph.color)
                shade = visual_director.glyph_shade(
                    glyph.part,
                    material_context,
                )
                base[index, 0:3] = glyph.position
                base[index, 3:6] = glyph.normal
                base[index, 6] = indexes.get(glyph.char, indexes["▒"])
                base[index, 7:10] = (
                    max(0, min(255, round(red * 255 * shade))) / 255,
                    max(0, min(255, round(green * 255 * shade))) / 255,
                    max(0, min(255, round(blue * 255 * shade))) / 255,
                )
                base[index, 10] = glyph.alpha / 255
                for weight_index, (identifier, weight) in enumerate(glyph.weights[:2]):
                    base[index, 11 + weight_index] = bone_ids[identifier]
                    base[index, 13 + weight_index] = weight
                component_id = component_ids[index]
                if component_id not in component_map:
                    component_map[component_id] = next_component
                    next_component += 1.0
                glyph_components[index] = component_map[component_id]
                glyph_inkable[index] = inkable[index]

            packed = np.empty((len(entity.glyphs), len(splats), 22), dtype="f4")
            packed[:, :, :15] = base[:, None, :]
            packed[:, :, 15] = entity_index
            packed[:, :, 19] = np.arange(len(entity.glyphs), dtype="f4")[:, None]
            packed[:, :, 20] = glyph_components[:, None]
            packed[:, :, 21] = glyph_inkable[:, None]
            for splat_index, (offset_x, offset_y, depth_bias) in enumerate(splats):
                packed[:, splat_index, 16] = offset_x
                packed[:, splat_index, 17] = offset_y
                packed[:, splat_index, 18] = depth_bias
            chunks.append(packed.reshape(-1, 22))
            source_glyphs += len(entity.glyphs)

        packed = np.concatenate(chunks)
        if self._cell_vao is not None:
            self._cell_vao.release()
        if self._instance_buffer is not None:
            self._instance_buffer.release()
        self._instance_buffer = self.ctx.buffer(packed.tobytes())
        self._cell_vao = self.ctx.vertex_array(self._cell_program, [
            (
                self._instance_buffer,
                "3f 3f 1f 4f 2f 2f 1f 2f 1f 1f 1f 1f/i",
                "in_position",
                "in_normal",
                "in_glyph",
                "in_color",
                "in_bone_ids",
                "in_bone_weights",
                "in_entity",
                "in_splat_offset",
                "in_splat_bias",
                "in_source_index",
                "in_component",
                "in_inkable",
            ),
        ])
        self._entities = entities
        self._entity_ids = identifiers
        self._bones = bones
        self._source_glyphs = source_glyphs
        self._instance_count = len(packed)

    def _detail_repaired_textures(self, rounds=8):
        if self.coverage != "detail":
            return self._cell_color, self._cell_meta, self._cell_component
        color = self._cell_color
        meta = self._cell_meta
        component = self._cell_component
        self.ctx.disable(moderngl.DEPTH_TEST)
        self.ctx.disable(moderngl.BLEND)
        for index in range(rounds):
            target_color, target_meta, target_component = (
                self._repair_textures[index % 2]
            )
            self._repair_framebuffers[index % 2].use()
            self.ctx.viewport = (0, 0, self.columns, self.rows)
            color.use(0)
            meta.use(1)
            component.use(2)
            self._repair_vao.render(moderngl.TRIANGLE_STRIP, vertices=4)
            color, meta, component = target_color, target_meta, target_component
        target_color, target_meta, target_component = (
            self._repair_textures[rounds % 2]
        )
        self._repair_framebuffers[rounds % 2].use()
        self.ctx.viewport = (0, 0, self.columns, self.rows)
        color.use(0)
        meta.use(1)
        component.use(2)
        self._repair_program["u_ink_pass"].value = 1
        self._repair_vao.render(moderngl.TRIANGLE_STRIP, vertices=4)
        self._repair_program["u_ink_pass"].value = 0
        color, meta, component = target_color, target_meta, target_component
        return color, meta, component

    def _stabilize_colors(self, xs, ys, colors):
        if self.temporal_smoothing <= 0.0:
            return
        indexes = ys.astype("i8") * self.columns + xs.astype("i8")
        current = colors[ys, xs, :3]
        valid = self._previous_color_valid[indexes]
        if np.any(valid):
            previous = self._previous_colors[indexes]
            amount = self.temporal_smoothing
            current[valid] = (
                previous[valid] * amount
                + current[valid] * (1.0 - amount)
            )
        current = np.rint(current * (255.0 / 16.0)) / (255.0 / 16.0)
        colors[ys, xs, :3] = current
        self._previous_colors.fill(0.0)
        self._previous_color_valid.fill(False)
        self._previous_colors[indexes] = current
        self._previous_color_valid[indexes] = True

    def _stabilize_glyphs(self, xs, ys, glyphs):
        indexes = ys.astype("i8") * self.columns + xs.astype("i8")
        current = glyphs.astype("i4")
        stable = self._stable_glyphs[indexes]
        candidate = self._candidate_glyphs[indexes]
        counts = self._candidate_counts[indexes]
        first = stable < 0
        same = stable == current
        pending_same = candidate == current
        counts = np.where(
            same,
            0,
            np.where(pending_same, counts + 1, 1),
        ).astype("u1")
        candidate = np.where(same, -1, current)
        promote = (~same) & (counts >= self.glyph_hold_frames)
        output = np.where(first | same | promote, current, stable)
        candidate = np.where(promote, -1, candidate)
        counts = np.where(promote | same, 0, counts)
        self._stable_glyphs.fill(-1)
        self._candidate_glyphs.fill(-1)
        self._candidate_counts.fill(0)
        self._stable_glyphs[indexes] = output
        self._candidate_glyphs[indexes] = candidate
        self._candidate_counts[indexes] = counts
        return output.astype("u2")

    def _stabilize_components(self, xs, ys, components):
        indexes = ys.astype("i8") * self.columns + xs.astype("i8")
        current = components.astype("i8")
        stable = self._stable_components[indexes]
        candidate = self._candidate_components[indexes]
        counts = self._component_counts[indexes]
        first = stable < 0
        same = stable == current
        pending_same = candidate == current
        counts = np.where(
            same,
            0,
            np.where(pending_same, counts + 1, 1),
        ).astype("u1")
        candidate = np.where(same, -1, current)
        promote = (~same) & (counts >= self.component_hold_frames)
        output = np.where(first | same | promote, current, stable)
        candidate = np.where(promote, -1, candidate)
        counts = np.where(promote | same, 0, counts)
        self._stable_components.fill(-1)
        self._candidate_components.fill(-1)
        self._component_counts.fill(0)
        self._stable_components[indexes] = output.astype("u4")
        self._candidate_components[indexes] = candidate
        self._component_counts[indexes] = counts
        return output.astype("u4")

    def render(
        self,
        poses: dict,
        *,
        camera=None,
        image: bool = False,
        cells: bool = False,
        cell_batch: bool = False,
    ) -> GpuFrame:
        if self._entities is None:
            raise RuntimeError("调用 prepare() 后才能渲染")
        started = perf_counter()
        entity_matrices = np.repeat(
            _identity()[None, :, :],
            MAX_ENTITIES,
            axis=0,
        )
        entity_rotations = np.repeat(
            _identity()[None, :, :],
            MAX_ENTITIES,
            axis=0,
        )
        bone_poses = [poses[identifier].get("bones", {}) for identifier in self._entity_ids]
        if any(pose != bone_poses[0] for pose in bone_poses[1:]):
            raise ValueError("同一 GPU 批次的实体必须共用同一骨骼姿态")
        for slot, identifier in enumerate(self._entity_ids):
            entity, rotation = _entity_transform(
                poses[identifier],
                self.cell_size,
                camera=camera,
                columns=self.columns,
                rows=self.rows,
                cell_aspect=self.cell_aspect,
            )
            entity_matrices[slot] = entity
            entity_rotations[slot] = rotation
        _active_bones, padded_bones = _bone_matrices(
            self._bones,
            {"bones": bone_poses[0]},
        )
        self._cell_program["u_bones"].write(_flat_matrices(padded_bones))
        self._cell_program["u_entities"].write(_flat_matrices(entity_matrices))
        self._cell_program["u_entity_rotations"].write(
            _flat_matrices(entity_rotations)
        )
        self._cell_program["u_perspective"].value = 0 if camera is None else 1

        self._cell_fbo.use()
        self.ctx.viewport = (0, 0, self.columns, self.rows)
        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.disable(moderngl.BLEND)
        self._cell_fbo.clear(color=(0.0, 0.0, 0.0, 0.0), depth=1.0)
        self._cell_vao.render(
            moderngl.POINTS,
            vertices=1,
            instances=self._instance_count,
        )

        display_color = self._cell_color
        display_meta = self._cell_meta
        display_component = self._cell_component
        if image or cells or cell_batch:
            display_color, display_meta, display_component = (
                self._detail_repaired_textures()
            )

        output = None
        if image:
            self._framebuffer.use()
            self.ctx.viewport = (
                0,
                0,
                self.columns * self.cell_size[0],
                self.rows * self.cell_size[1],
            )
            self.ctx.disable(moderngl.DEPTH_TEST)
            self.ctx.enable(moderngl.BLEND)
            self._framebuffer.clear(color=self.background, depth=1.0)
            display_color.use(0)
            display_meta.use(1)
            self._atlas.use(2)
            self._present_vao.render(moderngl.TRIANGLE_STRIP, vertices=4)
            width = self.columns * self.cell_size[0]
            height = self.rows * self.cell_size[1]
            output = Image.frombytes(
                "RGBA",
                (width, height),
                self._framebuffer.read(components=4),
            ).transpose(Image.Transpose.FLIP_TOP_BOTTOM).convert("RGB")

        selected = None
        selected_batch = None
        if cells or cell_batch:
            colors = np.frombuffer(
                display_color.read(),
                dtype="f4",
            ).reshape(self.rows, self.columns, 4)[::-1].copy()
            meta = np.frombuffer(
                display_meta.read(),
                dtype="f4",
            ).reshape(self.rows, self.columns, 4)[::-1]
            components = np.frombuffer(
                display_component.read(),
                dtype="f4",
            ).reshape(self.rows, self.columns, 4)[::-1]
            ys, xs = np.nonzero(colors[..., 3] > 0)
            self._stabilize_colors(xs, ys, colors)
            if cell_batch:
                rgb = np.clip(
                    np.rint(colors[ys, xs, :3] * 255),
                    0,
                    255,
                ).astype("u4")
                packed_colors = rgb[:, 0] | (rgb[:, 1] << 8) | (rgb[:, 2] << 16)
                selected_batch = GpuCellBatch(
                    xs=xs.astype("u2"),
                    ys=ys.astype("u2"),
                    zs=meta[ys, xs, 3].astype("f4"),
                    glyph_indexes=meta[ys, xs, 0].astype("u2"),
                    component_indexes=components[ys, xs, 0].astype("u4"),
                    source_indexes=meta[ys, xs, 1].astype("u4"),
                    entity_indexes=meta[ys, xs, 2].astype("u1"),
                    colors=packed_colors.astype("u4"),
                    alphas=np.clip(
                        np.rint(colors[ys, xs, 3] * 255),
                        1,
                        255,
                    ).astype("u1"),
                )
                stabilized = self._stabilize_glyphs(
                    xs,
                    ys,
                    selected_batch.glyph_indexes,
                )
                stable_components = self._stabilize_components(
                    xs,
                    ys,
                    selected_batch.component_indexes,
                )
                if not np.array_equal(
                    stabilized,
                    selected_batch.glyph_indexes,
                ) or not np.array_equal(
                    stable_components,
                    selected_batch.component_indexes,
                ):
                    selected_batch = GpuCellBatch(
                        xs=selected_batch.xs,
                        ys=selected_batch.ys,
                        zs=selected_batch.zs,
                        glyph_indexes=stabilized,
                        component_indexes=stable_components,
                        source_indexes=selected_batch.source_indexes,
                        entity_indexes=selected_batch.entity_indexes,
                        colors=selected_batch.colors,
                        alphas=selected_batch.alphas,
                    )
        if cells:
            selected_rows = []
            for y, x in zip(ys.tolist(), xs.tolist()):
                entity_slot = int(round(float(meta[y, x, 2])))
                entity = self._entities[entity_slot]
                glyph_index = int(round(float(meta[y, x, 1])))
                atlas_index = int(round(float(meta[y, x, 0])))
                source = entity.glyphs[glyph_index]
                red, green, blue = colors[y, x, :3]
                selected_rows.append(GpuCell(
                    x=x,
                    y=y,
                    z=float(meta[y, x, 3]),
                    char=self._glyph_chars[atlas_index],
                    color=_hex_color(float(red), float(green), float(blue)),
                    alpha=max(1, min(255, round(float(colors[y, x, 3]) * 255))),
                    glyph_index=glyph_index,
                    atlas_index=atlas_index,
                    source_char=source.char,
                    entity_id=entity.identifier,
                ))
            selected = tuple(sorted(
                selected_rows,
                key=lambda cell: (cell.entity_id, cell.glyph_index, cell.x, cell.y),
            ))

        self.ctx.finish()
        return GpuFrame(
            image=output,
            cells=selected,
            elapsed_ms=(perf_counter() - started) * 1000,
            cell_batch=selected_batch,
        )

    def benchmark(self, poses: dict, samples: int = 9) -> dict:
        values = []
        for _ in range(samples):
            values.append(self.render(poses).elapsed_ms)
        return {
            "median_ms": round(median(values), 3),
            "p95_ms": round(sorted(values)[-1], 3),
            "samples": samples,
        }

    def preview(
        self,
        poses: dict,
        output: str | Path,
        *,
        open_file: bool = True,
    ) -> GpuFrame:
        """Render, save, describe, and optionally open a generated preview."""
        target = Path(output).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            index = 2
            while True:
                candidate = target.with_name(
                    f"{target.stem}-{index}{target.suffix}"
                )
                if not candidate.exists():
                    target = candidate
                    break
                index += 1
        frame = self.render(poses, image=True, cells=True)
        frame.image.save(target)
        metadata_path = target.with_suffix(".json")
        metadata = {
            "image": str(target),
            "renderer": self.ctx.info.get("GL_RENDERER"),
            "opengl_version": self.ctx.info.get("GL_VERSION"),
            "canvas_cells": [self.columns, self.rows],
            "cell_pixels": list(self.cell_size),
            "source_entities": [
                {
                    "id": entity.identifier,
                    "glyphs": len(entity.glyphs),
                    "bones": len(entity.bones),
                }
                for entity in self._entities
            ],
            "selected_cells": len(frame.cells),
            "elapsed_ms": round(frame.elapsed_ms, 3),
        }
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        if open_file:
            if os.name != "nt":
                raise RuntimeError("自动打开预览目前只支持 Windows")
            os.startfile(str(target))
        return replace(
            frame,
            image_path=target,
            metadata_path=metadata_path,
        )

    def close(self) -> None:
        for item in (
            self._cell_vao,
            self._present_vao,
            self._repair_vao,
            self._instance_buffer,
            self._atlas,
            self._quad,
            self._depth,
            self._color,
            self._cell_depth,
            self._cell_component,
            self._cell_meta,
            self._cell_color,
        ):
            if item is not None:
                item.release()
        for pair in self._repair_textures:
            for item in pair:
                item.release()
        for item in (
            self._framebuffer,
            self._cell_fbo,
            *self._repair_framebuffers,
            self._present_program,
            self._repair_program,
            self._cell_program,
        ):
            if item is not None:
                item.release()
        self.ctx.release()


def availability() -> tuple[bool, str]:
    if moderngl is None:
        return False, str(_IMPORT_ERROR)
    return True, moderngl.__version__


if __name__ == "__main__":
    print(availability())
