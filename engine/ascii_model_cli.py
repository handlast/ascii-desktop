"""Command-line editing for sparse layered ASCII model projects."""

import argparse
import hashlib
import json
import os
import pprint
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import ascii_model
import glyph_coverage


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def renderer_digest():
    directory = Path(__file__).parent
    files = [directory / name for name in ("aquarium_scene.py", "character_surface.py",
             "ascii_model.py", "ascii_model_cli.py", "validate_models.py", "fish_art.py",
             "fish_art_baseline.py", "legacy_whale.py", "ascii_wallpaper.pyw")]
    files.append(directory / "data" / "fish_pattern_overrides.json")
    files.extend(sorted(directory.glob("test_*.py")))
    total = hashlib.sha256()
    for path in files:
        total.update(path.relative_to(directory).as_posix().encode("utf-8"))
        total.update(path.read_bytes())
    return total.hexdigest()


def receipt_path(preview):
    return Path(str(preview) + ".review.json")


def protect_inputs(output, *inputs):
    if any(Path(output).resolve() == Path(path).resolve() for path in inputs):
        raise ValueError("输出路径不能覆盖输入文件")


def approve_model(project, species, preview, directory=None):
    import aquarium_scene

    if species not in aquarium_scene.ALL_SPECIES:
        raise ValueError("未知鱼种")
    receipt = json.loads(receipt_path(preview).read_text(encoding="utf-8"))
    expected = {"version": 1, "project_sha256": digest(project),
                "renderer_sha256": renderer_digest(), "species": species,
                "preview_sha256": digest(preview)}
    if receipt != expected:
        raise ValueError("预览、模型或渲染代码已改变，需重新生成并检查预览")
    document = ascii_model.load(project)
    directory = directory or Path(__file__).with_name("approved_models")
    directory.mkdir(exist_ok=True)
    target = directory / f"{species}.json"
    signature = directory / f"{species}.sha256"
    if target.exists():
        history = directory / "history"
        history.mkdir(exist_ok=True)
        backup = history / f"{species}.{digest(target)}.json"
        if not backup.exists():
            shutil.copy2(target, backup)
    ascii_model.save(document, target)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="ascii", dir=directory,
                                         prefix=species + ".", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(digest(target) + "\n")
        os.replace(temporary, signature)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return target


def layer_index(model, selector):
    if type(selector) is int and 0 <= selector < len(model["layers"]):
        return selector
    if isinstance(selector, str):
        matches = [index for index, item in enumerate(model["layers"]) if item["name"] == selector]
        if len(matches) == 1:
            return matches[0]
    raise ValueError(f"无法唯一找到图层：{selector!r}")


def apply_operations(document, operations):
    if not isinstance(operations, list):
        raise ValueError("操作文件必须是 JSON 数组")
    for number, operation in enumerate(operations, 1):
        try:
            kind = operation["op"]
            distance = operation["lod"]
            if distance not in ascii_model.DISTANCES:
                raise ValueError("lod 必须是 near、mid 或 far")
            model = document["models"][distance]
            layers = model["layers"]
            if kind == "layer_add":
                item = ascii_model.layer(str(operation["name"]))
                item["opacity"] = operation.get("opacity", 255)
                position = operation.get("position", len(layers))
                if type(position) is not int or not 0 <= position <= len(layers):
                    raise ValueError("图层位置超出范围")
                layers.insert(position, item)
            elif kind == "resize":
                width, height = operation["width"], operation["height"]
                if type(width) is not int or type(height) is not int:
                    raise ValueError("宽高必须是整数")
                ascii_model.blank_model(width, height)
                outside = [(item, point) for item in layers for point in item["cells"]
                           if point[0] >= width or point[1] >= height]
                if outside and not operation.get("crop", False):
                    raise ValueError("缩小画布会丢失字符；确认时设置 crop 为 true")
                for item, point in outside:
                    del item["cells"][point]
                model["width"], model["height"] = width, height
            else:
                index = layer_index(model, operation["layer"])
                item = layers[index]
                if kind in {"set", "erase"}:
                    x, y = operation["x"], operation["y"]
                    if (type(x) is not int or type(y) is not int
                            or not 0 <= x < model["width"] or not 0 <= y < model["height"]):
                        raise ValueError("字符坐标超出画布")
                    if kind == "erase":
                        item["cells"].pop((x, y), None)
                    else:
                        item["cells"][(x, y)] = ascii_model._valid_cell((
                            operation["char"], operation["color"], operation.get("alpha", 255),
                            operation.get("ox", 0), operation.get("oy", 0)))
                elif kind == "layer_remove":
                    if len(layers) == 1:
                        raise ValueError("至少保留一个图层")
                    layers.pop(index)
                elif kind == "layer_move":
                    position = operation["position"]
                    if type(position) is not int or not 0 <= position < len(layers):
                        raise ValueError("图层位置超出范围")
                    layers.insert(position, layers.pop(index))
                elif kind == "layer_visible":
                    value = operation["visible"]
                    if type(value) is not bool:
                        raise ValueError("visible 必须为 true 或 false")
                    item["visible"] = value
                elif kind == "layer_opacity":
                    item["opacity"] = operation["opacity"]
                elif kind == "layer_rename":
                    item["name"] = str(operation["name"])
                else:
                    raise ValueError(f"未知操作：{kind}")
        except (KeyError, TypeError, IndexError, ValueError) as error:
            raise ValueError(f"第 {number} 个操作失败：{error}") from error
    ascii_model.serialize(document)
    return document


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="可编辑多层字符模型工具。图层索引从底层 0 开始。")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("species", help="以 JSON 列出鱼种代码及名称")

    create = commands.add_parser("new", help="创建空白三景别模型")
    create.add_argument("output", type=Path)
    create.add_argument("--name", default="未命名")
    create.add_argument("--width", type=int, default=120)
    create.add_argument("--height", type=int, default=48)

    convert = commands.add_parser("import-image", help="将图片转换为可编辑的三景别字符")
    convert.add_argument("image", type=Path)
    convert.add_argument("output", type=Path)
    convert.add_argument("--width", type=int, default=120)
    convert.add_argument("--keep-background", action="store_true")
    convert.add_argument("--tolerance", type=int, default=10)
    convert.add_argument("--no-crop", action="store_true", help="保留透明边缘和画布")
    convert.add_argument("--glyph-mode", choices=tuple(glyph_coverage.MODES),
                         default="natural", help="图像导入字符语法")

    existing = commands.add_parser("import-species", help="载入现有鱼种的字符模型")
    existing.add_argument("species")
    existing.add_argument("output", type=Path)
    existing.add_argument("--draft", action="store_true",
                          help="从当前草稿模型生成；默认从运行版快照生成")

    inspect = commands.add_parser("inspect", help="输出图层、尺寸和可选字符数据")
    inspect.add_argument("project", type=Path)
    inspect.add_argument("--cells", action="store_true")

    edit = commands.add_parser("apply", help="原子执行 JSON 操作数组；- 表示从标准输入读取")
    edit.add_argument("project", type=Path)
    edit.add_argument("operations")
    edit.add_argument("--output", type=Path)

    preview = commands.add_parser("preview", help="通过测试后以桌面渲染器预览三景别及方向")
    preview.add_argument("project", type=Path)
    preview.add_argument("--species", required=True)
    preview.add_argument("--output", type=Path, required=True)

    approve = commands.add_parser("approve", help="人工查看对应预览后安装模型；重启壁纸生效")
    approve.add_argument("project", type=Path)
    approve.add_argument("--species", required=True)
    approve.add_argument("--preview", type=Path, required=True)
    approve.add_argument("--reviewed", action="store_true", required=True,
                         help="明确声明已检查近、中、远景和两个方向的预览")

    export = commands.add_parser("export-python", help="导出保留全部字符数据的 Python 模型")
    export.add_argument("project", type=Path)
    export.add_argument("output", type=Path)

    args = parser.parse_args(argv)
    try:
        if args.command == "species":
            from aquarium_scene import SPECIES_LABELS

            print(json.dumps({"ok": True, "species": SPECIES_LABELS}, ensure_ascii=False))
            return 0
        elif args.command == "new":
            if not 3 <= args.width <= ascii_model.MAX_SIZE or not 3 <= args.height <= ascii_model.MAX_SIZE:
                raise ValueError("宽高必须为 3–240")
            document = ascii_model.new_document(args.name)
            for distance, divisor in zip(ascii_model.DISTANCES, (1, 2, 4)):
                document["models"][distance] = ascii_model.blank_model(
                    max(1, args.width // divisor), max(1, args.height // divisor))
            ascii_model.save(document, args.output)
        elif args.command == "import-image":
            protect_inputs(args.output, args.image)
            document = ascii_model.from_image(args.image, args.width, not args.keep_background,
                                              args.tolerance, not args.no_crop,
                                              args.glyph_mode)
            ascii_model.save(document, args.output)
        elif args.command == "import-species":
            document = ascii_model.from_species(args.species, baseline=not args.draft)
            ascii_model.save(document, args.output)
        elif args.command == "inspect":
            document = ascii_model.load(args.project)
            data = ascii_model.serialize(document)
            if not args.cells:
                for canvas in data["models"].values():
                    for item in canvas["layers"]:
                        item["cell_count"] = len(item.pop("cells"))
            print(json.dumps(data, ensure_ascii=False, indent=2))
            return 0
        elif args.command == "apply":
            document = ascii_model.load(args.project)
            if args.operations == "-":
                operations = json.load(sys.stdin.buffer)
            else:
                protect_inputs(args.output or args.project, args.operations)
                operations = json.loads(Path(args.operations).read_text(encoding="utf-8"))
            apply_operations(document, operations)
            ascii_model.save(document, args.output or args.project)
        elif args.command == "preview":
            import aquarium_scene
            from validate_models import render_previews

            if args.species not in aquarium_scene.ALL_SPECIES:
                raise ValueError("未知鱼种，使用 import-species 里的英文名称")
            protect_inputs(args.output, args.project)
            protect_inputs(receipt_path(args.output), args.project)
            project_hash = digest(args.project)
            code_hash = renderer_digest()
            document = ascii_model.load(args.project)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            receipt_path(args.output).write_text("{}\n", encoding="utf-8")
            tests = unittest.defaultTestLoader.discover(str(Path(__file__).parent), pattern="test_*.py")
            if not unittest.TextTestRunner(verbosity=1).run(tests).wasSuccessful():
                raise ValueError("自动检查未通过，停止生成验收预览")
            render_previews([args.species], args.output, document)
            if project_hash != digest(args.project) or code_hash != renderer_digest():
                raise ValueError("生成预览期间模型或渲染代码发生变化，请重新预览")
            receipt = {"version": 1, "project_sha256": project_hash, "renderer_sha256": code_hash,
                       "species": args.species, "preview_sha256": digest(args.output)}
            receipt_path(args.output).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            print(json.dumps({"ok": True, "output": str(args.output.resolve()),
                              "review": str(receipt_path(args.output).resolve())}, ensure_ascii=False))
            return 0
        elif args.command == "approve":
            target = approve_model(args.project, args.species, args.preview)
            print(json.dumps({"ok": True, "approved": str(target), "restart_required": True},
                             ensure_ascii=False))
            return 0
        else:
            protect_inputs(args.output, args.project)
            document = ascii_model.load(args.project)
            content = "# Editable ASCII model; load with ascii_model.deserialize(MODEL).\nMODEL = "
            args.output.write_text(content + pprint.pformat(ascii_model.serialize(document),
                                                           width=100, sort_dicts=False) + "\n", encoding="utf-8")
        print(json.dumps({"ok": True, "output": str((args.output or args.project).resolve())},
                         ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
