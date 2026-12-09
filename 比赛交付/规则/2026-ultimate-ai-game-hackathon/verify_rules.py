from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence"
SOURCES = (
    "event-page",
    "hackathon-rules",
    "faq",
    "code-of-conduct",
    "terms",
)

EVIDENCE_MARKERS = {
    "event-page": (
        "Anyone 18 or older",
        "1 to 6 people",
        "The game must be new and built for this hackathon",
        "A playable build",
        "which tools and models you used",
    ),
    "hackathon-rules": (
        "up to 80 characters",
        "up to 280 characters",
        "at least 100 words",
        "up to 5 minutes",
        "up to 300 MB",
        "up to 50 MB",
        "A public GitHub repository",
    ),
    "faq": (
        "Can my agent submit my project for me?",
        "Yes, and we encourage it.",
    ),
    "code-of-conduct": (
        "Supervise your agents.",
        "submit work your team made during the event",
    ),
    "terms": (
        "You must be 16 or older",
        "If an event's rules conflict with these terms, these terms win",
    ),
}

DOC_MARKERS = {
    "README.md": (
        "2027-01-31 23:59 GMT+1",
        "年满 18 岁",
        "规则优先级",
    ),
    "开发规则.md": (
        "1 至 6 人",
        "游戏本体必须为本次赛事新建",
        "评委必须能免费游玩",
        "Doctor Doom",
    ),
    "提交清单.md": (
        "playable build link",
        "Agent",
    ),
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    failures: list[str] = []

    for name in SOURCES:
        raw_path = EVIDENCE / f"{name}.html"
        text_path = EVIDENCE / f"{name}.txt"
        metadata_path = EVIDENCE / f"{name}.metadata.json"
        for path in (raw_path, text_path, metadata_path):
            if not path.is_file():
                failures.append(f"缺少证据文件: {path.relative_to(ROOT)}")

        if not raw_path.is_file() or not metadata_path.is_file():
            continue

        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        actual_hash = digest(raw_path)
        expected_hash = metadata.get("content_sha256")
        if metadata.get("status") != 200:
            failures.append(f"{name}: HTTP 状态不是 200")
        if actual_hash != expected_hash:
            failures.append(f"{name}: 原始 HTML 哈希与 metadata 不一致")

        haystack = raw_path.read_text(encoding="utf-8")
        if text_path.is_file():
            haystack += "\n" + text_path.read_text(encoding="utf-8")
            for marker in EVIDENCE_MARKERS[name]:
                if marker not in haystack:
                    failures.append(f"{name}: 提取文本缺少关键条款 {marker!r}")

    for name, markers in DOC_MARKERS.items():
        path = ROOT / name
        if not path.is_file():
            failures.append(f"缺少派生规则文档: {name}")
            continue
        text = path.read_text(encoding="utf-8")
        for marker in markers:
            if marker not in text:
                failures.append(f"{name}: 缺少必需标记 {marker!r}")

    if failures:
        for failure in failures:
            print(f"FAIL {failure}")
        print(f"FAILED {len(failures)} 项")
        return 1

    print(f"PASS 已校验 {len(SOURCES)} 个官方来源、哈希和关键条款")
    print(f"PASS 已校验 {len(DOC_MARKERS)} 份本地开发规则文档")
    return 0


if __name__ == "__main__":
    sys.exit(main())
