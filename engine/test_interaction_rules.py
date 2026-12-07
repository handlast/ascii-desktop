import json
import os
import sys
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.path.insert(0, os.fspath(HERE))

import interaction_rules  # noqa: E402
import semantic_plan  # noqa: E402


class InteractionRulesTest(unittest.TestCase):
    def setUp(self):
        plans = HERE / "examples" / "semantic-plan"
        self.carrot = semantic_plan.compile_plan(json.loads(
            (plans / "interactive-carrot.json").read_text(encoding="utf-8")
        ))
        self.rabbit = semantic_plan.compile_plan(json.loads(
            (plans / "interactive-rabbit.json").read_text(encoding="utf-8")
        ))
        rule_document = interaction_rules.load_rule_set(
            HERE / "examples" / "interaction-rules" / "carrot-rabbit.json"
        )
        self.world = interaction_rules.InteractionWorld(rule_document)
        self.world.register(
            self.carrot.entity,
            self.carrot.document,
            tags=("carrot", "edible", "plant", "pullable"),
            traits={"food_class": "plant"},
            state={"grounded": True, "pulled": False},
        )
        self.world.register(
            self.rabbit.entity,
            self.rabbit.document,
            tags=("rabbit", "animal", "herbivore"),
            traits={"diet": ["plant"]},
            state={"fed": False},
        )

    def observe(self, carrot_x=10, rabbit_x=40):
        self.world.observe({
            "trace": [
                {
                    "x": carrot_x,
                    "y": 10,
                    "z": 2.0,
                    "entity": self.carrot.entity.identifier,
                    "glyph_index": 0,
                },
                {
                    "x": carrot_x + 2,
                    "y": 10,
                    "z": 1.0,
                    "entity": self.carrot.entity.identifier,
                    "glyph_index": 0,
                },
                {
                    "x": rabbit_x,
                    "y": 10,
                    "z": 2.0,
                    "entity": self.rabbit.entity.identifier,
                    "glyph_index": 0,
                },
                {
                    "x": rabbit_x + 3,
                    "y": 10,
                    "z": 1.0,
                    "entity": self.rabbit.entity.identifier,
                    "glyph_index": 1,
                },
            ],
        })

    def test_click_pulls_a_grounded_carrot_and_holds_the_whole_entity(self):
        self.observe()
        hit = self.world.hit_test(10, 10)
        self.assertEqual(hit.entity_id, self.carrot.entity.identifier)
        self.assertEqual(hit.part, self.carrot.entity.glyphs[0].part)

        traces = self.world.click(10, 10, 1.0)
        carrot = self.world.get(self.carrot.entity.identifier)
        self.assertEqual([trace.rule_id for trace in traces], ["pull-carrot"])
        self.assertFalse(carrot.state["grounded"])
        self.assertTrue(carrot.state["pulled"])
        self.assertEqual(self.world.held_id, carrot.id)
        self.assertEqual(carrot.offset, [0.0, 4.5, 0.0])

    def test_held_food_is_consumed_only_by_a_compatible_eater(self):
        self.observe()
        self.world.click(10, 10, 1.0)
        traces = self.world.click(40, 10, 2.0)
        carrot = self.world.get(self.carrot.entity.identifier)
        rabbit = self.world.get(self.rabbit.entity.identifier)
        self.assertEqual([trace.rule_id for trace in traces], ["rabbit-eats-carrot"])
        self.assertTrue(rabbit.state["fed"])
        self.assertTrue(carrot.state["consumed"])
        self.assertFalse(carrot.visible)
        self.assertIsNone(self.world.held_id)
        self.assertEqual(self.world.emitted[-1]["event"], "rabbit.fed")
        self.assertEqual(len(self.world.scheduled), 1)
        self.assertEqual(self.world.update(6.9), ())
        regrown = self.world.update(7.0)
        self.assertEqual(
            [trace.rule_id for trace in regrown],
            ["regrow-carrot"],
        )
        self.assertTrue(carrot.visible)
        self.assertTrue(carrot.state["grounded"])
        self.assertFalse(carrot.state["pulled"])
        self.assertFalse(carrot.state["consumed"])
        self.assertFalse(rabbit.state["fed"])
        self.assertEqual(
            carrot.pose["anchor"],
            carrot.home_pose["anchor"],
        )

    def test_contact_is_computed_over_observed_whole_entity_bounds(self):
        self.observe(carrot_x=10, rabbit_x=11)
        self.assertEqual(
            self.world.contact_pairs(),
            (tuple(sorted((
                self.carrot.entity.identifier,
                self.rabbit.entity.identifier,
            ))),),
        )

    def test_contact_enter_can_trigger_a_declarative_rule(self):
        world = interaction_rules.InteractionWorld({
            "format": interaction_rules.RULE_FORMAT,
            "rules": [{
                "id": "carrot-touches-rabbit",
                "domain": "physical",
                "when": {
                    "event": "contact.enter",
                    "source": {"has_tag": "carrot"},
                    "target": {"has_tag": "rabbit"},
                },
                "require": [
                    {"subject": "source", "state": "grounded", "equals": True},
                ],
                "do": [
                    {
                        "op": "set_state",
                        "subject": "target",
                        "key": "touched",
                        "value": True,
                    },
                ],
            }],
        })
        for asset, tags, state in (
            (self.carrot, ("carrot",), {"grounded": True}),
            (self.rabbit, ("rabbit",), {"touched": False}),
        ):
            world.register(
                asset.entity,
                asset.document,
                tags=tags,
                state=state,
            )
        traces = world.dispatch_contact(
            self.carrot.entity.identifier,
            self.rabbit.entity.identifier,
            3.0,
        )
        self.assertEqual([trace.rule_id for trace in traces], [
            "carrot-touches-rabbit",
        ])
        self.assertTrue(
            world.get(self.rabbit.entity.identifier).state["touched"]
        )

    def test_invalid_rule_operation_is_rejected_before_runtime(self):
        with self.assertRaises(interaction_rules.InteractionRuleError):
            interaction_rules.validate_rule_set({
                "format": interaction_rules.RULE_FORMAT,
                "rules": [{
                    "id": "unsafe",
                    "domain": "physical",
                    "when": {
                        "event": "click",
                        "target": {"has_tag": "carrot"},
                    },
                    "require": [],
                    "do": [{"op": "run_python"}],
                }],
            })


if __name__ == "__main__":
    unittest.main()
