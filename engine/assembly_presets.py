"""Compose a rigid attachment into a glyph rig in rest-space coordinates."""

from dataclasses import replace
import math

import glyph_vectors as gv


def attach_rigid(host, attachment, *, socket_bone=None, offset_xyz=(0, 0, 0),
                 rotation_deg=(0, 0, 0), scale=1.0, part_prefix="attachment"):
    """Bake a rigid prop into the host rest rig, optionally following one joint.

    Offset is in host rest axes, measured from the socket joint when supplied.
    The prop can be any rigid glyph entity; a second articulated rig is rejected.
    """
    if attachment.bones or any(glyph.weights for glyph in attachment.glyphs):
        raise ValueError("刚性挂接不接受自带骨骼的部件")
    if (len(offset_xyz) != 3 or len(rotation_deg) != 3
            or not all(math.isfinite(v) for v in (*offset_xyz, *rotation_deg))
            or not math.isfinite(scale) or scale <= 0
            or not isinstance(part_prefix, str) or not part_prefix):
        raise ValueError("挂接需要有限的三轴偏移、角度、正缩放和有效前缀")
    socket = next((b for b in host.bones if b.identifier == socket_bone), None)
    if socket_bone is not None and socket is None:
        raise ValueError(f"挂接骨骼不存在: {socket_bone}")
    origin = gv._add(socket.rest_joint if socket else (0, 0, 0), offset_xyz)
    rotation = gv.rotation_matrix(tuple(map(math.radians, rotation_deg)))
    weights = ((socket_bone, 1.0),) if socket else ()
    attached = tuple(
        replace(glyph,
                position=gv._add(origin, gv._matrix_vector(rotation, gv._scale(glyph.position, scale))),
                normal=gv._matrix_vector(rotation, glyph.normal),
                weights=weights,
                part=f"{part_prefix}/{glyph.part}" if glyph.part else part_prefix)
        for glyph in attachment.glyphs
    )
    result = replace(host, glyphs=host.glyphs + attached)
    gv._validate_entity(result)
    return result
