import runpy
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace

import ascii_model


class ModelerWindowTest(unittest.TestCase):
    def test_existing_whale_is_rendered_and_brush_can_be_undone(self):
        source = Path(__file__).with_name("ascii_modeler.pyw")
        modeler = runpy.run_path(str(source))["Modeler"]
        root = tk.Tk()
        root.withdraw()
        app = modeler(root)
        try:
            root.update_idletasks()
            app.replace_document(ascii_model.from_species("blue_whale"))
            app.render()
            self.assertIsNotNone(app.picture.getbbox())
            item = app.model["layers"][app.selected_index()]
            point = (0, 0)
            old = item["cells"].get(point)
            app.start_stroke(SimpleNamespace(x=1, y=1), False)
            app.paint(SimpleNamespace(x=app.cw * 4 + 1, y=1), False)
            app.end_stroke()
            self.assertNotEqual(item["cells"].get(point), old)
            self.assertTrue(all((x, 0) in item["cells"] for x in range(5)))
            app.undo()
            self.assertEqual(item["cells"].get(point), old)
        finally:
            if app.pending is not None:
                root.after_cancel(app.pending)
            app._close_surface()
            root.destroy()


if __name__ == "__main__":
    unittest.main()
