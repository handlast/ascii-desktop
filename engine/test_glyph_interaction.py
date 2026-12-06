import copy
import math

import pytest

from glyph_interaction import ContactTracker, PreparedContacts, sample_contacts
import glyph_scene_io as io
import glyph_vectors as gv
import interaction_demo
import motion_presets as presets


def scene(a, b):
    glyphs = []
    motions = {}
    for identifier, points in (("a", a), ("b", b)):
        vectors = [gv.GlyphVector(p, (0, 0, 1), identifier, "#ffffff", part=f"point-{i}")
                   for i, p in enumerate(points)]
        glyphs.append(gv.VectorEntity(identifier, identifier, "test", "test", tuple(vectors)))
        motions[identifier] = presets.motion(base_pose={"anchor": [12, 6, 0]})
    return io.engine_source(gv.capture_motion_scene(glyphs, motions, (0,), 24, 13))


def test_same_screen_cell_has_no_contact_when_depth_is_separate():
    source = scene([(0, 0, 0)], [(0, 0, 3)])
    report, frame = sample_contacts(source, 0, radius=.75)
    assert not report["contacts"]
    assert {cell["entity"] for cell in frame["trace"]} == {"b"}


def test_broad_phase_overlap_does_not_bridge_gap_between_samples():
    source = scene([(-3, 0, 0), (3, 0, 0)], [(0, 0, 0)])
    report, _ = sample_contacts(source, 0, radius=1)
    assert not report["contacts"]
    assert io.inspect_source(source, 0, padding=1)["overlaps"]


def test_ball_tangent_is_contact_and_keeps_part_provenance():
    source = scene([(0, 0, 0)], [(0.5, 0, 0)])
    report, _ = sample_contacts(source, 0, radius=.25)
    assert report["contacts"] == [{
        "entities": ["a", "b"],
        "witnesses_by_part_pair": [{
            "parts": ["point-0", "point-0"], "glyph_indices": [0, 0],
            "witness_center_distance": .5, "world_contact_xyz": pytest.approx([12.25, -12.6, 0.0]),
        }],
    }]
    assert not sample_contacts(source, 0, radius=.25, radii={"a": .125})[0]["contacts"]


def test_collision_follows_bone_rotation():
    source = scene([(3, 0, 0)], [(0, 3, 0)])
    source["entities"][0]["bones"] = [{"id": "joint", "parent": None, "rest_joint": [0, 0, 0]}]
    source["entities"][0]["glyphs"][0]["weights"] = [["joint", 1]]
    source["motions"]["a"]["tracks"] = [presets.linear(("bones", "joint", 2), math.pi / 2)]
    assert not sample_contacts(source, 0, radius=.25)[0]["contacts"]
    assert sample_contacts(source, 1, radius=.25)[0]["contacts"]


def test_object_reacts_to_enter_stay_exit_without_mutating_scene():
    source = interaction_demo.build_source()
    before = copy.deepcopy(source)
    frames = interaction_demo.run_demo(source)
    assert source == before
    assert [[e["type"] for e in frame["events"]] for frame in frames] == [
        [], [], ["enter"], ["stay"], ["exit"],
    ]
    assert [item["display"]["ascii"][4][12] for item in frames] == ["o", "o", "!", "!", "o"]
    assert frames[2]["events"][0]["world_contact_xyz"] == [12, -8.4, -.125]
    assert "world_contact_xyz" not in frames[-1]["events"][0]
    assert [item["display"]["active"] for item in frames] == [False, False, True, True, False]


def test_validates_inputs_and_tracker_is_chronological():
    source = scene([(0, 0, 0)], [(0, 0, 0)])
    with pytest.raises(ValueError, match="半径"):
        sample_contacts(source, 0, radius=float("nan"))
    with pytest.raises(ValueError, match="ID"):
        sample_contacts(source, 0, radii={"unknown": 1})
    tracker = ContactTracker()
    report = sample_contacts(source, 0)[0]
    tracker.update(report)
    with pytest.raises(ValueError, match="严格递增"):
        tracker.update(report)


def test_prepared_contact_sampler_freezes_source_and_owns_configuration():
    source = scene([(0, 0, 0)], [(0, 0, 0)])
    overrides = {"a": .5}
    prepared = PreparedContacts(source, radii=overrides)
    source["motions"]["b"]["base_pose"]["anchor"][2] = 5
    overrides["a"] = .125
    report, _ = prepared.sample(0)
    assert report["contacts"]
    assert report["radii"]["a"] == .5
    report["radii"]["a"] = .25
    assert prepared.sample(1)[0]["radii"]["a"] == .5
    assert not sample_contacts(source, 0)[0]["contacts"]


def test_prepared_and_one_shot_use_identical_pose_and_render():
    source = interaction_demo.build_source()
    prepared = PreparedContacts(source)
    for timestamp in (0, 0.75, 1.125, 2):
        report, frame = prepared.sample(timestamp)
        assert (report, frame) == sample_contacts(source, timestamp)
        assert frame == io.render_source(source, timestamp)


def test_broad_phase_prunes_separated_boxes_and_preserves_tangencies():
    from itertools import combinations
    from glyph_interaction import _candidate_pairs, _overlaps

    bounds = {f"item-{i}": ((i * 5, i * 5 + 1), (0, 1), (0, 1))
              for i in range(120)}
    bounds["touching"] = ((46, 48), (0, 1), (0, 1))
    bounds["different-y"] = ((46, 48), (2, 3), (0, 1))
    exhaustive = [p for p in combinations(sorted(bounds), 2)
                  if _overlaps(*(bounds[k] for k in p))]
    assert _candidate_pairs(bounds) == exhaustive == [("item-9", "touching")]


def test_skipping_occlusion_diagnostics_preserves_picture_and_collision():
    source = scene([(0, 0, 0)], [(0, 0, .5)])
    a, full = PreparedContacts(source).sample(0)
    b, fast = PreparedContacts(source, include_cross_occlusions=False).sample(0)
    assert a == b and a["contacts"]
    assert full["cross_occlusions"] and not fast["cross_occlusions"]
    assert full["ascii"] == fast["ascii"] and full["trace"] == fast["trace"]
