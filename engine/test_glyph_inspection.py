"""Check that deformation, rendering and spatial inspection use one pose."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

import glyph_scene_io as io
import glyph_vectors as gv


def stretch_source():
    def glyph(x, y, z, char, part):
        return gv.GlyphVector((x, y, z), (0, 0, 1), char, "#336699", part=part)

    fin = gv.VectorEntity(
        "fin", "伸展的鳍", "fin", "glyph",
        (glyph(0, -1, -1, "F", "root"), glyph(2, 1, 1, "T", "tip")),
        description="根部固定，尖端向右伸长",
    )
    target = gv.VectorEntity(
        "target", "目标", "marker", "glyph",
        (glyph(-1, -1, -1, "[", "edge"), glyph(1, 2, 1, "]", "edge")),
    )
    motions = {
        "fin": {"format": gv.MOTION_FORMAT, "base_pose": {"anchor": [4, 6, 0]},
                "tracks": [{"target": ["scale", 0], "mode": "linear", "rate": 1}]},
        "target": {"format": gv.MOTION_FORMAT, "base_pose": {"anchor": [9, 6, 1]},
                   "tracks": []},
    }
    scene = gv.capture_motion_scene((fin, target), motions, (0, 2), 26, 12)
    return json.loads(json.dumps(io.engine_source(scene)))


def test_stretch_moves_render_tip_part_and_collider_together():
    source = stretch_source()
    start, touch, end = (io.inspect_source(source, t) for t in (0, 1, 2))
    assert not start["overlaps"]
    assert touch["overlaps"][0]["kind"] == "boundary_contact"
    assert end["overlaps"][0]["kind"] == "volume_overlap"
    assert end["overlaps"][0]["entities"] == ["fin", "target"]
    assert end["overlaps"][0]["intersection"]["min"][0] == 8
    for time, report, expected_x in ((0, start, 6), (2, end, 10)):
        fin = report["entities"][0]
        tip = fin["parts"][1]
        trace = io.render_source(source, time)["trace"]
        tip_cell = next(cell for cell in trace if cell["entity"] == "fin"
                        and cell["glyph_index"] == 1)
        assert fin["world_bounds"]["max"][0] == expected_x
        assert tip["part"] == "tip"
        assert tip["world_bounds"]["max"][0] == tip_cell["x"] == expected_x
        assert fin["parts"][0]["world_bounds"]["min"][0] == 4


def test_two_dimensional_overlap_is_not_a_depth_collision():
    source = stretch_source()
    source["motions"]["target"]["base_pose"]["anchor"][2] = 20
    source["entities"][1]["glyphs"][1]["position"][1] = 1
    report = io.inspect_source(source, 2)
    assert not report["overlaps"]
    # The far marker and the tip share a screen cell, despite separated world depth.
    assert io.render_source(source, 2)["cross_occlusions"]


def test_offscreen_glyphs_still_define_collider():
    source = stretch_source()
    source["motions"]["fin"]["base_pose"]["anchor"][0] = -30
    report = io.inspect_source(source, 2, padding=0.5)
    fin = report["entities"][0]
    assert fin["visible_cells"] == 0
    assert fin["glyph_count"] == 2
    assert fin["world_bounds"]["max"][0] == -24
    assert fin["collider"]["max"][0] == -23.5


def test_cli_reads_source_and_emits_inspection_json(tmp_path):
    saved = tmp_path / "scene.json"
    saved.write_text(json.dumps(stretch_source()), encoding="utf-8")
    out = subprocess.check_output(
        [sys.executable, str(Path(io.__file__)), str(saved), "--inspect-at", "2"],
        encoding="utf-8",
    )
    report = json.loads(out)
    assert report["format"] == "glyph-inspection/1"
    assert report["overlaps"][0]["kind"] == "volume_overlap"


@pytest.mark.parametrize("padding", [-1, float("nan"), float("inf")])
def test_invalid_padding_is_rejected(padding):
    with pytest.raises(ValueError, match="碰撞边距"):
        io.inspect_source(stretch_source(), 0, padding=padding)
