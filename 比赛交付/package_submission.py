"""Build a clean, runnable hackathon zip without research/temp directories."""

from __future__ import annotations

import hashlib
import json
import os
import zipfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE / "engine").is_dir() else HERE.parent
ENGINE = ROOT / "engine"
OUTPUT = HERE / "Ascll-DeepSea-Hackathon.zip"

HACKATHON_FILES = (
    "README.md",
    "RUNBOOK.md",
    "AI_DISCLOSURE.md",
    "JUDGING_MAP.md",
    "THIRD_PARTY.md",
    "AI_REVIEW_PROOF.md",
    "submission.json",
    "verification.json",
    "START-DEMO.cmd",
    "START-DEMO.ps1",
    "verify_submission.py",
    "render_demo_media.py",
    "Ascll-DeepSea.ascai.md",
    "Ascll-Vector-Demo.ascai.md",
    "demo-poster.png",
    "demo-loop.gif",
    "demo-contact-sheet.jpg",
)

ROOT_FILES = (
    "Install-AscllWallpaper.ps1",
    "Open-ControlPanel.ps1",
    "Uninstall-AscllWallpaper.ps1",
    "requirements.txt",
)

ENGINE_EXCLUDES = (
    "model_drafts",
    "docs",
    "__pycache__",
    ".git-upstream",
)


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _engine_files():
    for path in sorted(ENGINE.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(ENGINE)
        if any(part in ENGINE_EXCLUDES for part in relative.parts):
            continue
        if "history" in relative.parts and relative.parts[0] == "approved_models":
            continue
        if path.suffix in {".pyc", ".log"} or path.name in {
            "README.md",
            "config.json",
        }:
            continue
        yield path, (Path("engine") / relative).as_posix()


def build():
    required = [
        HERE / name for name in HACKATHON_FILES
    ] + [
        ROOT / name for name in ROOT_FILES
    ] + [
        ENGINE / "LICENSE",
    ]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing submission files: {missing}")

    entries = []
    for name in HACKATHON_FILES:
        path = HERE / name
        entries.append((path, name))
    for name in ROOT_FILES:
        path = ROOT / name
        entries.append((path, name))
    entries.append((ENGINE / "LICENSE", "LICENSE"))
    entries.extend(_engine_files())
    entries = sorted(dict((destination, source) for source, destination in entries).items())

    manifest = {
        "format": "ascll-hackathon-package/1",
        "files": [],
    }
    temporary = OUTPUT.with_suffix(".zip.tmp")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for destination, source in entries:
            data = source.read_bytes()
            entry = {
                "path": destination,
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
            manifest["files"].append(entry)
            archive.writestr(f"Ascll-DeepSea/{destination}", data)
        archive.writestr(
            "Ascll-DeepSea/MANIFEST.json",
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        )
    os.replace(temporary, OUTPUT)
    with zipfile.ZipFile(OUTPUT) as archive:
        bad = archive.testzip()
        if bad:
            raise RuntimeError(f"corrupt packaged file: {bad}")
    return OUTPUT, len(entries) + 1


if __name__ == "__main__":
    path, count = build()
    print(json.dumps({
        "ok": True,
        "output": str(path.resolve()),
        "bytes": path.stat().st_size,
        "sha256": _sha256(path),
        "entries": count,
    }, ensure_ascii=False))
