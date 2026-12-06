import glyph_scene_io as io
from mechanical_demo import demo_recipe, demo_source
from action_library import apply_recipe


def test_reusing_geometry_keeps_cells_and_observer_identical():
    source = apply_recipe(demo_source(), demo_recipe())
    compiled = io.prepare_source(source)
    for t in (0, 0.7, 2):
        a, b = [], []
        def observer(events):
            return lambda entity, index, xyz: events.append((entity.identifier, index, xyz))
        assert io.render_source(source, t, on_world_glyph=observer(a)) == compiled.render(
            t, on_world_glyph=observer(b),
        )
        assert a and a == b
    expected = compiled.render(1)
    source["motions"]["factory-arm"]["tracks"].clear()
    assert compiled.render(1) == expected
    assert io.render_source(source, 1) != expected


def test_transient_pose_overrides_match_explicit_scene_edit():
    source = apply_recipe(demo_source(), demo_recipe())
    compiled = io.prepare_source(source)
    expected = compiled.render(1)
    override = {"factory-arm": {"anchor": [35, 23, 0]}}
    actual = compiled.render(1, base_pose_overrides=override)
    source["motions"]["factory-arm"]["base_pose"]["anchor"] = [35, 23, 0]
    assert actual == io.render_source(source, 1)
    assert expected == compiled.render(1)
    assert actual != expected
