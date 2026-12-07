"""OpenGL raster backend for the dynamic world coverage grid."""

from __future__ import annotations

try:
    import moderngl
    import numpy as np
except ImportError as error:  # pragma: no cover - environment dependent
    moderngl = None
    np = None
    _IMPORT_ERROR = error
else:
    _IMPORT_ERROR = None


VERTEX_SHADER = """
#version 330

in vec3 in_position;
in float in_active;
in vec4 in_color;
in float in_char;
in float in_coverage;
in float in_part;

uniform vec3 u_eye;
uniform vec3 u_forward;
uniform vec3 u_right;
uniform vec3 u_up;
uniform vec2 u_grid;
uniform float u_focal;
uniform float u_aspect;
uniform float u_near;
uniform float u_far;
uniform vec3 u_fog_color;

flat out vec4 v_color;
flat out float v_char;
flat out float v_part;
flat out float v_distance;
out vec2 v_local;

const vec2 CORNERS[4] = vec2[4](
    vec2(-1.0, -1.0),
    vec2( 1.0, -1.0),
    vec2(-1.0,  1.0),
    vec2( 1.0,  1.0)
);

void main() {
    vec3 relative = in_position - u_eye;
    float distance = dot(relative, u_forward);
    if (
        in_active < 0.5
        || distance < u_near
        || distance > u_far
    ) {
        gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
        gl_PointSize = 0.0;
        v_color = vec4(0.0);
        v_char = 0.0;
        v_part = 0.0;
        v_distance = 1.0e30;
        v_local = vec2(2.0);
        return;
    }

    vec2 center = vec2(
        u_grid.x * 0.5
            + dot(relative, u_right) / distance * u_focal,
        u_grid.y * 0.5
            - dot(relative, u_up) / distance * u_focal / u_aspect
    );
    vec2 radius = max(
        vec2(0.62),
        vec2(
            u_focal * in_coverage / distance,
            u_focal * in_coverage / distance / u_aspect
        )
    );
    vec2 local = CORNERS[gl_VertexID] * 1.15;
    vec2 cell = center + local * radius;
    vec2 ndc = cell / u_grid * 2.0 - 1.0;
    gl_Position = vec4(
        ndc.x,
        -ndc.y,
        clamp(distance / u_far, 0.000001, 0.999999),
        1.0
    );

    float fog = min(
        0.72,
        pow(clamp((distance - 32.0) / (u_far - 32.0), 0.0, 1.0), 0.82)
    );
    v_color = vec4(mix(in_color.rgb, u_fog_color, fog), in_color.a);
    v_char = in_char;
    v_part = in_part;
    v_distance = distance;
    v_local = local;
}
"""


FRAGMENT_SHADER = """
#version 330

flat in vec4 v_color;
flat in float v_char;
flat in float v_part;
flat in float v_distance;
in vec2 v_local;

layout(location=0) out uvec4 out_cell;

void main() {
    if (v_color.a <= 0.001 || dot(v_local, v_local) > 1.32) {
        discard;
    }
    uvec3 color = uvec3(round(clamp(v_color.rgb, 0.0, 1.0) * 255.0));
    uint alpha = uint(round(clamp(v_color.a, 0.0, 1.0) * 255.0));
    out_cell = uvec4(
        uint(round(v_char)),
        color.r | (color.g << 8) | (color.b << 16),
        uint(round(v_part)) | (alpha << 8),
        uint(round(v_distance * 64.0))
    );
}
"""


def availability() -> tuple[bool, str]:
    if moderngl is None or np is None:
        return False, str(_IMPORT_ERROR)
    return True, moderngl.__version__


class GpuCoverageRasterizer:
    """Re-rasterize mutable coverage arrays without rebuilding the scene."""

    def __init__(self, columns: int, rows: int):
        if moderngl is None or np is None:
            raise RuntimeError("GPU coverage requires numpy and moderngl") from _IMPORT_ERROR
        self.columns = int(columns)
        self.rows = int(rows)
        self.ctx = moderngl.create_standalone_context(require=330)
        self._static_buffer = None
        self._dynamic_buffer = None
        self._vao = None
        self._count = 0
        self._static_revision = None
        self._static_sources = None

        self._cell = self.ctx.texture(
            (self.columns, self.rows),
            4,
            dtype="u4",
        )
        self._depth = self.ctx.depth_texture((self.columns, self.rows))
        self._framebuffer = self.ctx.framebuffer(
            [self._cell],
            self._depth,
        )
        self._empty_cells = np.zeros(
            (self.columns, self.rows, 4),
            dtype="u4",
        ).tobytes()
        self._program = self.ctx.program(
            vertex_shader=VERTEX_SHADER,
            fragment_shader=FRAGMENT_SHADER,
        )
        self._program["u_grid"].value = (self.columns, self.rows)
        self._program["u_fog_color"].value = (7 / 255, 25 / 255, 35 / 255)

    def _sync_buffers(
        self,
        colors,
        alphas,
        char_codes,
        coverage,
        part_ids,
        static_revision,
    ) -> None:
        count = len(colors)
        sources = tuple(
            id(values)
            for values in (colors, alphas, char_codes, coverage, part_ids)
        )
        if (
            self._count == count
            and self._static_revision == static_revision
            and self._static_sources == sources
            and self._static_buffer is not None
        ):
            return
        red = (colors & 255).astype("f4") / 255.0
        green = ((colors >> 8) & 255).astype("f4") / 255.0
        blue = ((colors >> 16) & 255).astype("f4") / 255.0
        static = np.column_stack((
            red,
            green,
            blue,
            alphas.astype("f4") / 255.0,
            char_codes.astype("f4"),
            coverage.astype("f4"),
            part_ids.astype("f4"),
        ))
        self._static_buffer = self.ctx.buffer(static.tobytes())
        self._dynamic_buffer = self.ctx.buffer(
            np.zeros((count, 4), dtype="f4").tobytes()
        )
        if self._vao is not None:
            self._vao.release()
        self._vao = self.ctx.vertex_array(
            self._program,
            [
                (
                    self._dynamic_buffer,
                    "3f 1f/i",
                    "in_position",
                    "in_active",
                ),
                (
                    self._static_buffer,
                    "4f 1f 1f 1f/i",
                    "in_color",
                    "in_char",
                    "in_coverage",
                    "in_part",
                ),
            ],
        )
        self._count = count
        self._static_revision = static_revision
        self._static_sources = sources

    def render(
        self,
        positions,
        active,
        offsets,
        colors,
        alphas,
        char_codes,
        coverage,
        part_ids,
        eye,
        forward,
        right,
        camera_up,
        focal,
        cell_aspect,
        near,
        far,
        *,
        static_revision=0,
    ):
        self._sync_buffers(
            colors,
            alphas,
            char_codes,
            coverage,
            part_ids,
            static_revision,
        )
        dynamic = np.empty((len(positions), 4), dtype="f4")
        dynamic[:, :3] = positions
        dynamic[:, :3] += offsets
        dynamic[:, 3] = active
        self._dynamic_buffer.write(dynamic.tobytes())

        self._program["u_eye"].value = tuple(eye)
        self._program["u_forward"].value = tuple(forward)
        self._program["u_right"].value = tuple(right)
        self._program["u_up"].value = tuple(camera_up)
        self._program["u_focal"].value = float(focal)
        self._program["u_aspect"].value = float(cell_aspect)
        self._program["u_near"].value = float(near)
        self._program["u_far"].value = float(far)

        self._framebuffer.use()
        self.ctx.viewport = (0, 0, self.columns, self.rows)
        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.disable(moderngl.BLEND)
        self.ctx.depth_func = "<"
        self._cell.write(self._empty_cells)
        self._framebuffer.clear(depth=1.0)
        self._vao.render(
            moderngl.TRIANGLE_STRIP,
            vertices=4,
            instances=self._count,
        )

        cells = np.frombuffer(
            self._cell.read(),
            dtype="<u4",
        ).reshape(self.rows, self.columns, 4)[::-1]
        alpha = (cells[..., 2] >> 8) & 255
        visible = alpha > 0
        depth = np.full(self.columns * self.rows, -1.0e30, dtype="f4")
        output_colors = np.zeros(self.columns * self.rows, dtype="u4")
        output_alphas = np.zeros(self.columns * self.rows, dtype="u1")
        output_chars = np.zeros(self.columns * self.rows, dtype="u4")
        output_parts = np.zeros(self.columns * self.rows, dtype="u1")
        indexes = np.flatnonzero(visible)
        if len(indexes):
            packed = cells.reshape(-1, 4)[indexes]
            depth[indexes] = -packed[:, 3].astype("f4") / 64.0
            output_colors[indexes] = packed[:, 1]
            output_alphas[indexes] = alpha.reshape(-1)[indexes]
            output_chars[indexes] = packed[:, 0]
            output_parts[indexes] = (packed[:, 2] & 255).astype("u1")
        return (
            depth,
            output_colors,
            output_alphas,
            output_chars,
            output_parts,
        )

    def close(self) -> None:
        for item in (
            self._vao,
            self._static_buffer,
            self._dynamic_buffer,
            self._cell,
            self._depth,
            self._framebuffer,
            self._program,
        ):
            if item is not None:
                item.release()
        self.ctx.release()
