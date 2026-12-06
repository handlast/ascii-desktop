"""Test deterministic scene changes driven by current contact events."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from glyph_interaction import ContactTracker, PreparedContacts
from glyph_scene_io import prepare_source, render_source
import interaction_rules as rules


def event(kind, a, b, **extra):
    return {"type": kind, "entities": [a, b], **extra}


def ids(source):
    return {item["id"] for item in source["entities"]}


def test_two_object_spawn_replays_and_does_not_repeat_on_stay():
    source, recipe = rules.demo_recipe()
    original = deepcopy(source)
    tracker, sampler = ContactTracker(), PreparedContacts(source)
    report, _ = sampler.sample(1)
    events = tracker.update(report)
    result, effects = rules.apply_rules(source, recipe, events, 1, contact_report=report)
    created = effects[0]["created_id"]
    assert source == original and ids(result) == {"sensor", "shuttle", created}
    assert result["motions"][created]["base_pose"]["anchor"] == pytest.approx([12, 4, -.125])
    assert created in {cell["entity"] for cell in render_source(result, 1)["trace"]}
    assert rules.apply_rules(result, recipe, events, 1, contact_report=report) == (result, [])
    following, _ = sampler.sample(1.125)
    assert rules.apply_rules(result, recipe, tracker.update(following), 1.125) == (result, [])


def test_merge_uses_authored_template_and_consumes_both():
    source, recipe = rules.demo_recipe("merge")
    recipe["rules"][0]["placement"] = "authored"
    recipe["templates"]["spark"]["pose"] = {"anchor": [8, 3, 1], "scale": [2, 1, 1]}
    result, effects = rules.apply_rules(source, recipe, [event("enter", "sensor", "shuttle")], 1)
    created = effects[0]["created_id"]
    assert effects[0]["removed_ids"] == ["sensor", "shuttle"]
    assert ids(result) == result["motions"].keys() == {created}
    assert result["motions"][created]["base_pose"] == recipe["templates"]["spark"]["pose"]
    frame = prepare_source(result).render(1)
    assert frame["ascii"][3][8] == "*"


def _with_circle():
    source, recipe = rules.demo_recipe("merge")
    circle = deepcopy(source["entities"][0])
    circle["id"] = "circle"
    source["entities"].append(circle)
    source["motions"]["circle"] = deepcopy(source["motions"]["sensor"])
    recipe["rules"][0].update(
        entities=["sensor", "shuttle", "circle"],
        contacts=[["circle", "sensor"], ["circle", "shuttle"]],
        consume=["sensor", "shuttle"], placement="anchor_midpoint",
    )
    return source, recipe


def test_three_object_contact_requires_all_links_and_keeps_catalyst():
    source, recipe = _with_circle()
    present = [event("enter", "circle", "sensor")]
    assert rules.apply_rules(source, recipe, present, .8) == (source, [])
    full = [event("stay", "circle", "sensor"), event("enter", "shuttle", "circle")]
    result, effects = rules.apply_rules(source, recipe, full, 1)
    assert len(effects) == 1
    assert ids(result) == {"circle", effects[0]["created_id"]}
    assert effects[0]["removed_ids"] == ["sensor", "shuttle"]
    assert result["motions"]["circle"] == source["motions"]["circle"]
    assert rules.apply_rules(result, recipe, full, 1.2) == (result, [])
    assert not rules.apply_rules(source, recipe, [
        event("stay", "circle", "sensor"), event("stay", "circle", "shuttle"),
    ], 1)[1]


def test_conflicts_do_not_consume_objects_twice_and_are_order_independent():
    source, recipe = _with_circle()
    first = dict(recipe["rules"][0], id="ab", entities=["circle", "sensor"],
                 contacts=[["circle", "sensor"]], consume=["sensor"])
    other = dict(recipe["rules"][0], id="bc", entities=["sensor", "shuttle"],
                 contacts=[["sensor", "shuttle"]], consume=["sensor", "shuttle"])
    recipe["rules"] = [other, first]
    events = [event("enter", "sensor", "shuttle"), event("enter", "circle", "sensor")]
    result, effects = rules.apply_rules(source, recipe, events, 1)
    assert [e["rule_id"] for e in effects] == ["ab"]
    assert "sensor" not in ids(result) and "shuttle" in ids(result)
    recipe["rules"].reverse()
    assert rules.apply_rules(source, recipe, list(reversed(events)), 1) == (result, effects)


@pytest.mark.parametrize(
    ("change", "error"),
    [({"template": "missing"}, "不存在"), ({"action": "teleport"}, "spawn"),
     ({"consume": ["ghost"]}, "规则中的"), ({"contacts": [["sensor", "ghost"]]}, "组外"),
     ({"contacts": [["sensor", "shuttle"]]}, "必须连接")],
)
def test_invalid_recipe_rejected(change, error):
    source, recipe = _with_circle()
    recipe["rules"][0].update(change)
    with pytest.raises(ValueError, match=error):
        rules.apply_rules(source, recipe, [], 0)


def test_contact_anchor_converts_world_y_and_ignores_stale_or_missing_events():
    source, recipe = rules.demo_recipe()
    fresh = event("enter", "sensor", "shuttle", world_contact_xyz=[9, -4.2, -.1],
                  timestamp_seconds=1.0)
    result, effects = rules.apply_rules(source, recipe, [fresh], 1)
    assert effects[0]["anchor"] == pytest.approx([9, 2, -.1])
    assert rules.apply_rules(source, recipe, [fresh], 2) == (source, [])
    assert rules.apply_rules(source, recipe, [event("enter", "sensor", "shuttle")], 1) == (source, [])
    assert rules.apply_rules(result, recipe, [fresh], .9) == (result, [])


def test_cli_writes_valid_final_sources(tmp_path):
    subprocess.run([sys.executable, str(Path(rules.__file__)), str(tmp_path)], check=True)
    for action, count in (("spawn", 3), ("merge", 1)):
        result = json.loads((tmp_path / f"{action}-demo.result.json").read_text(encoding="utf-8"))
        effects = json.loads((tmp_path / f"{action}-demo.events.json").read_text(encoding="utf-8"))
        assert len(ids(result)) == count
        assert sum(len(entry["effects"]) for entry in effects) == 1
        assert render_source(result, 2)["ascii"]


def test_prepared_rules_freeze_recipe_and_only_decode_templates_once(monkeypatch):
    source, recipe = rules.demo_recipe()
    calls = []
    original = rules.io._read_entities

    def spy(document):
        calls.append(document["entities"][0]["id"])
        return original(document)

    monkeypatch.setattr(rules.io, "_read_entities", spy)
    recipe["rules"][0]["placement"] = "anchor_midpoint"
    prepared = rules.PreparedRules(source, recipe)
    assert calls == ["spark"]
    recipe["templates"]["spark"]["entity"]["glyphs"][0]["glyph"] = "@"
    recipe["rules"][0]["action"] = "merge"
    # The same prepared dispatcher accepts a revised scene, not frozen poses.
    source["motions"]["sensor"]["base_pose"]["anchor"][0] = 16
    assert prepared.apply(source, [event("stay", "sensor", "shuttle")], .9) == (source, [])
    result, effects = prepared.apply(source, [event("enter", "sensor", "shuttle")], 1)
    assert calls == ["spark"]
    assert ids(result) == {"sensor", "shuttle", effects[0]["created_id"]}
    marker = next(entity for entity in result["entities"] if entity["id"] == effects[0]["created_id"])
    assert marker["glyphs"][0]["glyph"] == "*"
    assert effects[0]["anchor"][0] == 14
