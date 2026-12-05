"""Launch the pseudo-3D colossal-squid scene in the existing wallpaper host."""

from __future__ import annotations

import argparse
import importlib.util
import logging
import sys
import traceback
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import desktop  # noqa: E402
import scenes  # noqa: E402
import vector_scene  # noqa: E402


def _load_wallpaper_app():
    path = HERE / "ascii_wallpaper.pyw"
    spec = importlib.util.spec_from_file_location("ascii_wallpaper_vector_host", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载壁纸主程序")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--aquarium", action="store_true", help="preview the integrated scene")
    args = parser.parse_args()
    if args.aquarium and not args.preview:
        parser.error("--aquarium requires --preview")
    wallpaper = _load_wallpaper_app()
    scenes.SCENES["vector_squid"] = vector_scene.ColossalSquidScene
    scenes.SCENE_LABELS["vector_squid"] = "Pseudo-3D Colossal Squid"
    wallpaper.ALL_SCENES["vector_squid"] = vector_scene.ColossalSquidScene
    logging.basicConfig(
        filename=str(HERE / "vector_squid_wallpaper.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    desktop.set_dpi_aware()
    if not args.preview:
        wallpaper.stop_existing()
        if not desktop.claim_single_instance(8000):
            logging.info("another wallpaper instance is already running")
            return
        desktop.efficiency_mode()
    wallpaper.aquarium_scene.RELEASE_BASELINE = not args.preview
    try:
        wallpaper.App(
            preview=args.preview,
            scene_override="shark" if args.aquarium else "vector_squid",
        ).run()
    except Exception:
        logging.error("crashed:\n%s", traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
