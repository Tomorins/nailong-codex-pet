from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "output" / "nailong"
SHEET_PATH = OUTPUT_DIR / "spritesheet.webp"
SOUND_PATH = OUTPUT_DIR / "sound" / "laugh.wav"
THUMBNAIL_PATH = ROOT / "assets" / "nailong" / "previews-final" / "01-idle.png"
PACKAGE_PATH = OUTPUT_DIR / "nailong-demipet-v1.0.1.demipet"

FRAME_WIDTH = 192
FRAME_HEIGHT = 208
FRAME_COUNT = 8


def action(row: int, duration_ms: int, mode: str = "loop") -> dict[str, object]:
    value: dict[str, object] = {
        "frames": {"row": row, "start": 0, "count": FRAME_COUNT},
        "frameDurationMs": duration_ms,
        "mode": mode,
    }
    if mode == "once":
        value["returnTo"] = "previous"
    return value


def build_manifest() -> dict[str, object]:
    return {
        "schemaVersion": 1,
        "id": "nailong",
        "name": "奶龙",
        "version": "1.0.1",
        "description": "会跑跳、捧腹大笑、托腮思考，也会穿西装认真敲代码的奶龙桌宠。",
        "thumbnail": "thumbnail.png",
        "renderer": {
            "type": "sprite-sheet",
            "sheet": "spritesheet.webp",
            "frameWidth": FRAME_WIDTH,
            "frameHeight": FRAME_HEIGHT,
            "columns": FRAME_COUNT,
        },
        "actions": {
            "idle": action(0, 140),
            "running-right": action(1, 95),
            "running-left": action(2, 95),
            "waving-laugh": action(3, 105, "once"),
            "hover-laugh": action(3, 105),
            "jumping-success-laugh": action(4, 105, "once"),
            "failed": action(5, 150, "once"),
            "waiting": action(6, 160),
            "running-suit-coding": action(7, 100),
            "review-suit-coding": action(8, 145),
        },
        "bindings": {
            "system.idle": {"action": "idle"},
            "agent.thinking": {"action": "waiting"},
            "agent.working": {"action": "running-suit-coding"},
            "agent.reviewing": {"action": "review-suit-coding"},
            "agent.success": {"action": "jumping-success-laugh", "sound": "laugh"},
            "agent.failure": {"action": "failed"},
            "motion.right": {"action": "running-right"},
            "motion.left": {"action": "running-left"},
            "interaction.hover": {"action": "hover-laugh", "sound": "laugh-loop"},
            "interaction.tap": {"action": "waving-laugh", "sound": "laugh"},
        },
        "sounds": {
            "laugh": {"source": "sound/laugh.wav", "volume": 0.7},
            "laugh-loop": {"source": "sound/laugh.wav", "volume": 0.7, "loop": True},
        },
    }


def main() -> None:
    for source in (SHEET_PATH, SOUND_PATH, THUMBNAIL_PATH):
        if not source.is_file():
            raise FileNotFoundError(f"Missing package asset: {source}")

    with Image.open(SHEET_PATH) as sheet:
        expected_width = FRAME_WIDTH * FRAME_COUNT
        if sheet.width != expected_width or sheet.height < FRAME_HEIGHT * 9:
            raise ValueError(
                f"Unexpected spritesheet size {sheet.size}; expected {expected_width}x{FRAME_HEIGHT * 9} or taller"
            )

    manifest = json.dumps(build_manifest(), ensure_ascii=False, indent=2).encode("utf-8")
    PACKAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(PACKAGE_PATH, "w", compression=ZIP_DEFLATED, compresslevel=9) as package:
        package.writestr("pet.json", manifest)
        package.write(SHEET_PATH, "spritesheet.webp")
        package.write(THUMBNAIL_PATH, "thumbnail.png")
        package.write(SOUND_PATH, "sound/laugh.wav")

    print(f"Wrote {PACKAGE_PATH}")
    print(f"Size: {PACKAGE_PATH.stat().st_size} bytes")


if __name__ == "__main__":
    main()
