
import pytest

from action_demo import build_rabbit
from assembly_presets import attach_rigid
from evolution_demo import armor, build, run_demo


def test_rigid_attachment_uses_mount_pivot_and_preserves_original_rig():
    animal = build_rabbit()
    prop = armor()
    result = attach_rigid(animal, prop, socket_bone="ear-left", offset_xyz=(1, 2, 3),
                          rotation_deg=(0, 0, 90), scale=2, part_prefix="hat")
    attached = result.glyphs[len(animal.glyphs)]
    x, y, z = prop.glyphs[0].position
    assert attached.position == pytest.approx((7 - 2 * y, 12 + 2 * x, 4.8 + 2 * z))
    assert attached.part == "hat/chest"
    assert attached.weights == (("ear-left", 1),)
    assert result.bones == animal.bones
    assert result.glyphs[:len(animal.glyphs)] == animal.glyphs


def test_three_object_recipe_waits_for_both_and_leaves_catalyst():
    source, rules = build()
    frames = run_demo(source, rules)
    assert [len(frame["effects"]) for frame in frames] == [0, 0, 1, 0]
    assert set(frames[1]["ids"]) == {"rabbit", "armor", "circle"}
    assert "circle" in frames[2]["ids"]
    assert set(frames[2]["ids"]).isdisjoint({"rabbit", "armor"})
    assert len(frames[2]["ids"]) == 2 and frames[2]["ids"] == frames[3]["ids"]
    assert frames[2]["ascii"] != frames[1]["ascii"]
