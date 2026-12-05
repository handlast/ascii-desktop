import json
import random
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import aquarium_scene
import glyph_scene_io as io
import glyph_shape as shape
import glyph_vectors as gv
import squid_snapshot
import vector_scene
from test_glyph_inspection import stretch_source


def anonymous_fixture():
    """Give a model identical sample counts and dimensions but different shape."""
    def entity(identifier, points):
        return gv.VectorEntity(
            identifier, "withheld label", "withheld kind", "withheld material",
            tuple(gv.GlyphVector((x, y, 0), (0, 0, 1), "X", "#FFFFFF",
                                 part="withheld part") for x, y in points),
            description="withheld description",
        )
    bottom = [(x, 0) for x in range(6)]
    a = entity("withheld-A", bottom + [(0, y) for y in range(1, 6)])
    b = entity("withheld-B", bottom + [(5, y) for y in range(1, 6)])
    motion = {"format": gv.MOTION_FORMAT, "tracks": [], "base_pose": {"anchor": [10, 10, 0]}}
    return io.engine_source(gv.capture_motion_scene(
        (a, b), {a.identifier: motion, b.identifier: motion}, (0,), 26, 18,
    ))


def test_numeric_footprints_distinguish_mirror_shapes_without_labels():
    report = shape.describe_source(anonymous_fixture(), 0, resolution=10, anonymous=True)
    assert "withheld" not in json.dumps(report)
    a, b = report["entities"]
    assert [a["id"], b["id"]] == ["object-1", "object-2"]
    assert a["extent_xyz"] == b["extent_xyz"] == [5, 5, 0]
    assert a["glyph_count"] == b["glyph_count"] == 11
    assert a["projections"]["xy"]["rows_low_to_high"][-1] == [[0, 0]]
    assert b["projections"]["xy"]["rows_low_to_high"][-1] == [[9, 9]]
    assert a["projections"]["xy"]["rows_low_to_high"][0] == b["projections"]["xy"]["rows_low_to_high"][0]


def test_shape_follows_stretch_and_keeps_offscreen_glyphs():
    source = stretch_source()
    source["motions"]["fin"]["base_pose"]["anchor"][0] = -30
    start, end = (shape.describe_source(source, t)["entities"][0] for t in (0, 2))
    assert start["extent_xyz"] == [2, 2, 2]
    assert end["extent_xyz"] == [6, 2, 2]
    assert end["glyph_count"] == 2
    assert io.inspect_source(source, 2)["entities"][0]["visible_cells"] == 0
    assert end["parts"][1]["max_from_entity_min"][0] == 6


def test_snapshot_uses_displayed_shift_without_changing_shape():
    with patch.object(aquarium_scene, "RELEASE_BASELINE", False):
        scene = vector_scene.ColossalAquarium(512, 152, random.Random(16), 2.1)
    scene._over_budget = True
    scene._aquarium_trace(0)
    first = squid_snapshot.shape(scene.capture_squid_snapshot())
    scene._aquarium_trace(.05)
    second = squid_snapshot.shape(scene.capture_squid_snapshot())
    assert second["cell_shift"] == [2, 0]
    assert second["projection_sample_seconds"] == 0
    assert second["timestamp_seconds"] == .05
    a, b = first["entities"][0], second["entities"][0]
    assert b["origin_xyz"][0] == round(a["origin_xyz"][0] + 2, 5)
    assert a["projections"] == b["projections"]
    assert a["parts"] == b["parts"]
    assert {"fin-1", "mantle", "tentacle-8"} <= {p["part"] for p in b["parts"]}


def test_shape_cli_writes_numeric_json(tmp_path):
    source = tmp_path / "scene.json"
    source.write_text(json.dumps(anonymous_fixture()), encoding="utf-8")
    result = subprocess.check_output(
        [sys.executable, str(Path(io.__file__)), str(source), "--shape-at", "0", "--anonymous"],
        encoding="utf-8",
    )
    assert json.loads(result)["format"] == "glyph-shape/1"


def test_point_geometry_has_one_bin_and_one_slice():
    source = stretch_source()
    source["entities"][0]["glyphs"] = source["entities"][0]["glyphs"][:1]
    fin = shape.describe_source(source, 0)["entities"][0]
    assert fin["extent_xyz"] == [0, 0, 0]
    assert fin["projections"]["xy"]["rows_low_to_high"] == [[[0, 0]]]
    assert fin["long_axis_profile"]["equal_slices_low_to_high"] == [
        {"glyph_count": 1, "spans": [0, 0]},
    ]
