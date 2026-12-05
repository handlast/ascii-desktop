import json
import random
import unittest
from unittest.mock import patch

import aquarium_scene
import squid_snapshot
import vector_scene


class SquidSnapshotTest(unittest.TestCase):
    def test_actual_frame_replays_fresh_reused_and_clicked(self):
        with patch.object(aquarium_scene, "RELEASE_BASELINE", False):
            scene = vector_scene.ColossalAquarium(512, 152, random.Random(16), 2.1)
        grid = aquarium_scene.CompactGrid(512, 152)
        scene._over_budget = True

        def paint_and_check(timestamp):
            with patch.object(scene, "_paint_colossal", wraps=scene._paint_colossal) as paint:
                scene.frame(grid, timestamp, 0.05)
                trace = paint.call_args.args[1]
            snapshot = json.loads(json.dumps(scene.capture_squid_snapshot(), allow_nan=False))
            self.assertEqual(squid_snapshot.replay(snapshot), trace)
            report = squid_snapshot.inspect(snapshot)
            self.assertEqual(report["entities"][0]["visible_cells"], len(trace))
            self.assertEqual(report["timestamp_seconds"], timestamp)
            return snapshot, report, trace

        with self.assertRaises(RuntimeError):
            scene.capture_squid_snapshot()
        fresh, first, _ = paint_and_check(0.0)
        self.assertEqual(fresh["cell_shift"], [0, 0])
        reused, second, trace = paint_and_check(0.05)
        self.assertTrue(scene._projection_reused)
        self.assertEqual(reused["projected_at"], 0.0)
        self.assertEqual(reused["source"], fresh["source"])
        self.assertEqual(reused["cell_shift"][0], 2)

        def fin_box(report):
            parts = report["entities"][0]["parts"]
            return next(part["world_bounds"] for part in parts
                        if part["part"] and "fin" in part["part"])

        old, moved = fin_box(first), fin_box(second)
        self.assertEqual(moved["min"][0], old["min"][0] + 2)
        self.assertEqual(moved["max"][2], old["max"][2])
        self.assertEqual(moved["min"][1], old["min"][1] - reused["cell_shift"][1] * 2.1)

        x, y, *_ = trace[len(trace) // 2]
        scene.handle_click(x, y, 0.07)
        self.assertEqual(scene.clicked_at, 0.07)
        clicked, third, _ = paint_and_check(0.1)
        self.assertFalse(scene._projection_reused)
        self.assertEqual(clicked["projected_at"], 0.1)
        self.assertEqual(clicked["cell_shift"], [0, 0])
        self.assertNotEqual(clicked["source"]["motions"], fresh["source"]["motions"])
        self.assertNotEqual(fin_box(third)["max"][2], moved["max"][2])


if __name__ == "__main__":
    unittest.main()
