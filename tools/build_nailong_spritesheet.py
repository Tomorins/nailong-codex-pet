from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from nailong_rig import build_gaze_frames as build_rig_gaze_frames
from nailong_rig import render_all_actions


ROOT = Path(__file__).resolve().parents[1]
PREVIEW_DIR = ROOT / "assets" / "nailong" / "previews-final"
REAL_FRAME_DIR = ROOT / "assets" / "nailong" / "frames-real"
ANIMATION_DIR = ROOT / "assets" / "nailong" / "animations-rigged"
OUTPUT_DIR = ROOT / "output" / "nailong"
DIAGNOSTIC_PATH = ROOT / "assets" / "nailong" / "spritesheet-diagnostic.jpg"
CODEX_UPLOAD_PATH = OUTPUT_DIR / "nailong-codex-upload.webp"

CELL_WIDTH = 192
CELL_HEIGHT = 208
FRAME_COUNT = 8


@dataclass(frozen=True)
class Transform:
    scale_x: float = 1.0
    scale_y: float = 1.0
    rotation: float = 0.0
    offset_x: int = 0
    offset_y: int = 0


def load_preview(name: str) -> Image.Image:
    image = Image.open(PREVIEW_DIR / name).convert("RGBA")
    if image.size != (CELL_WIDTH, CELL_HEIGHT):
        raise ValueError(f"{name} must be {CELL_WIDTH}x{CELL_HEIGHT}, got {image.size}")
    return image


def load_real_frames(action: str) -> list[Image.Image]:
    frames = [
        Image.open(REAL_FRAME_DIR / action / f"{index:02d}.png").convert("RGBA")
        for index in range(FRAME_COUNT)
    ]
    for index, frame in enumerate(frames):
        if frame.size != (CELL_WIDTH, CELL_HEIGHT):
            raise ValueError(f"{action} frame {index} has invalid size {frame.size}")
        if frame.getchannel("A").getbbox() is None:
            raise ValueError(f"{action} frame {index} is empty")
    return frames


def transform_subject(image: Image.Image, transform: Transform) -> Image.Image:
    alpha_box = image.getchannel("A").getbbox()
    if alpha_box is None:
        raise ValueError("Cannot animate an empty frame")

    subject = image.crop(alpha_box)
    width = max(1, round(subject.width * transform.scale_x))
    height = max(1, round(subject.height * transform.scale_y))
    subject = subject.resize((width, height), Image.Resampling.LANCZOS)
    if transform.rotation:
        subject = subject.rotate(
            transform.rotation,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )

    original_center_x = (alpha_box[0] + alpha_box[2]) / 2
    original_bottom = alpha_box[3]
    x = round(original_center_x + transform.offset_x - subject.width / 2)
    y = round(original_bottom + transform.offset_y - subject.height)

    frame = Image.new("RGBA", (CELL_WIDTH, CELL_HEIGHT), (0, 0, 0, 0))
    frame.alpha_composite(subject, (x, y))
    low_alpha = frame.getchannel("A").point(lambda value: 255 if value <= 12 else 0)
    frame.paste((0, 0, 0, 0), mask=low_alpha)
    return frame


def build_frames(source: Image.Image, transforms: list[Transform]) -> list[Image.Image]:
    if len(transforms) != FRAME_COUNT:
        raise ValueError(f"Each standard state needs {FRAME_COUNT} transforms")
    return [transform_subject(source, transform) for transform in transforms]


IDLE = [
    Transform(1.000, 1.000),
    Transform(1.004, 0.997, -0.3, 0, 0),
    Transform(1.008, 0.994, -0.5, 0, 1),
    Transform(1.004, 0.997, -0.2, 0, 0),
    Transform(1.000, 1.000),
    Transform(0.996, 1.003, 0.3, 0, -1),
    Transform(0.992, 1.006, 0.5, 0, -1),
    Transform(0.996, 1.003, 0.2, 0, -1),
]

WALK_RIGHT = [
    Transform(1.000, 1.000, -1.2, 0, 0),
    Transform(1.008, 0.992, -0.4, 1, -2),
    Transform(1.012, 0.987, 0.5, 1, -4),
    Transform(1.006, 0.994, 1.0, 1, -2),
    Transform(1.000, 1.000, 1.2, 0, 0),
    Transform(1.008, 0.992, 0.4, -1, -2),
    Transform(1.012, 0.987, -0.5, -1, -4),
    Transform(1.006, 0.994, -1.0, -1, -2),
]

WALK_LEFT = [
    Transform(t.scale_x, t.scale_y, -t.rotation, -t.offset_x, t.offset_y)
    for t in WALK_RIGHT
]

LAUGH = [
    Transform(0.990, 1.010, -1.8, 0, 0),
    Transform(1.012, 0.988, -0.8, 0, -2),
    Transform(1.025, 0.975, 0.8, 0, -4),
    Transform(1.010, 0.990, 1.8, 0, -2),
    Transform(0.990, 1.010, 1.8, 0, 0),
    Transform(1.012, 0.988, 0.8, 0, -2),
    Transform(1.025, 0.975, -0.8, 0, -4),
    Transform(1.010, 0.990, -1.8, 0, -2),
]

FAILED = [
    Transform(1.000, 1.000),
    Transform(1.003, 0.997, -0.3, 0, 1),
    Transform(1.006, 0.994, -0.5, 0, 2),
    Transform(1.003, 0.997, -0.3, 0, 1),
    Transform(1.000, 1.000),
    Transform(0.998, 1.002, 0.2, 0, 0),
    Transform(0.996, 1.004, 0.4, 0, -1),
    Transform(0.998, 1.002, 0.2, 0, 0),
]

WAITING = [
    Transform(1.000, 1.000, -0.8, 0, 0),
    Transform(1.002, 0.998, -0.4, 0, -1),
    Transform(1.004, 0.996, 0.0, 0, -2),
    Transform(1.002, 0.998, 0.4, 0, -1),
    Transform(1.000, 1.000, 0.8, 0, 0),
    Transform(1.002, 0.998, 0.4, 0, -1),
    Transform(1.004, 0.996, 0.0, 0, -2),
    Transform(1.002, 0.998, -0.4, 0, -1),
]

CODING = [
    Transform(1.000, 1.000, -0.5, -2, 0),
    Transform(1.000, 0.997, -0.3, -1, -1),
    Transform(1.000, 0.994, -0.1, 0, -2),
    Transform(1.000, 0.997, 0.1, 1, -1),
    Transform(1.000, 1.000, 0.5, 2, 0),
    Transform(1.000, 0.997, 0.3, 1, -1),
    Transform(1.000, 0.994, 0.1, 0, -2),
    Transform(1.000, 0.997, -0.1, -1, -1),
]

REVIEW = [
    Transform(1.000, 1.000, -0.4, 0, 0),
    Transform(1.002, 0.998, -0.2, -1, -1),
    Transform(1.004, 0.996, 0.0, -1, -2),
    Transform(1.002, 0.998, 0.2, 0, -1),
    Transform(1.000, 1.000, 0.4, 0, 0),
    Transform(1.002, 0.998, 0.2, 1, -1),
    Transform(1.004, 0.996, 0.0, 1, -2),
    Transform(1.002, 0.998, -0.2, 0, -1),
]


def redirect_pupils(image: Image.Image, angle_degrees: float) -> Image.Image:
    directed = image.copy()
    draw = ImageDraw.Draw(directed)
    radians = math.radians(angle_degrees)
    pupil_dx = round(math.sin(radians) * 2.2)
    pupil_dy = round(-math.cos(radians) * 2.0)

    for center_x, center_y, green in (
        (81, 30, (142, 176, 100, 255)),
        (109, 30, (137, 171, 96, 255)),
    ):
        draw.ellipse(
            (center_x - 4, center_y - 4, center_x + 4, center_y + 4),
            fill=green,
        )
        new_x = center_x + pupil_dx
        new_y = center_y + pupil_dy
        draw.ellipse((new_x - 3, new_y - 3, new_x + 3, new_y + 3), fill=(5, 4, 2, 255))
    return directed


def build_gaze_frames(idle: Image.Image) -> list[Image.Image]:
    frames: list[Image.Image] = []
    for direction in range(16):
        angle = direction * 22.5
        radians = math.radians(angle)
        directed = redirect_pupils(idle, angle)
        transform = Transform(
            rotation=math.sin(radians) * 0.7,
            offset_x=round(math.sin(radians) * 2),
            offset_y=round(-math.cos(radians)),
        )
        frames.append(transform_subject(directed, transform))
    return frames


def save_animation_preview(name: str, frames: list[Image.Image], duration_ms: int) -> None:
    background = (246, 244, 240, 255)
    preview_frames = []
    for frame in frames:
        flattened = Image.new("RGBA", frame.size, background)
        flattened.alpha_composite(frame)
        preview_frames.append(flattened.convert("RGB"))
    save_options: dict[str, object] = {
        "save_all": True,
        "append_images": preview_frames[1:],
        "duration": duration_ms,
        "optimize": True,
    }
    # Failure is a one-shot reaction that holds its slumped final pose. The
    # other states are continuous loops.
    if name != "failed":
        save_options["loop"] = 0
    preview_frames[0].save(ANIMATION_DIR / f"{name}.gif", **save_options)


def save_all_actions_preview(standard_rows: list[tuple[str, list[Image.Image], int]]) -> None:
    labels = (
        "1 Idle",
        "2 Run Right",
        "3 Run Left",
        "4 Belly Laugh",
        "5 Belly Laugh",
        "6 Failed",
        "7 Waiting",
        "8 Suit Coding",
        "9 Suit Review",
    )
    tile_height = CELL_HEIGHT + 20
    preview_frames: list[Image.Image] = []
    for frame_index in range(FRAME_COUNT):
        preview = Image.new("RGB", (CELL_WIDTH * 3, tile_height * 3), (31, 31, 31))
        draw = ImageDraw.Draw(preview)
        for action_index, (_, frames, _) in enumerate(standard_rows):
            row, column = divmod(action_index, 3)
            x = column * CELL_WIDTH
            y = row * tile_height
            tile = Image.new("RGBA", (CELL_WIDTH, CELL_HEIGHT), (31, 31, 31, 255))
            tile.alpha_composite(frames[frame_index])
            preview.paste(tile.convert("RGB"), (x, y))
            draw.text((x + 6, y + CELL_HEIGHT + 3), labels[action_index], fill=(240, 240, 240))
        preview_frames.append(preview)
    preview_frames[0].save(
        ANIMATION_DIR / "all-actions-preview.gif",
        save_all=True,
        append_images=preview_frames[1:],
        duration=120,
        loop=0,
        optimize=True,
    )


def build() -> None:
    ANIMATION_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    actions, debug_manifest = render_all_actions()
    idle = actions["idle"]
    right = actions["running-right"]
    left = actions["running-left"]
    laugh = actions["laugh"]
    failed = actions["failed"]
    waiting = actions["waiting"]
    coding = actions["coding"]
    review = actions["review"]

    standard_rows = [
        ("idle", idle, 140),
        ("running-right", right, 95),
        ("running-left", left, 95),
        ("waving-laugh", laugh, 105),
        ("jumping-success-laugh", laugh, 105),
        ("failed", failed, 150),
        ("waiting", waiting, 160),
        ("running-suit-coding", coding, 100),
        ("review-suit-coding", review, 145),
    ]

    gaze_frames = build_rig_gaze_frames(idle[0])
    all_rows = [frames for _, frames, _ in standard_rows]
    all_rows.extend((gaze_frames[:8], gaze_frames[8:]))

    for frame_index in range(FRAME_COUNT):
        assert standard_rows[3][1][frame_index].tobytes() == standard_rows[4][1][frame_index].tobytes()
        assert left[frame_index].tobytes() == right[frame_index].transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes()

    sheet = Image.new(
        "RGBA",
        (CELL_WIDTH * FRAME_COUNT, CELL_HEIGHT * len(all_rows)),
        (0, 0, 0, 0),
    )
    for row_index, frames in enumerate(all_rows):
        for frame_index, frame in enumerate(frames):
            sheet.alpha_composite(
                frame,
                (frame_index * CELL_WIDTH, row_index * CELL_HEIGHT),
            )

    output_path = OUTPUT_DIR / "spritesheet.webp"
    sheet.save(output_path, "WEBP", lossless=True, quality=100, method=6, exact=True)
    # Current Codex desktop uploads use only the nine standard action rows.
    # Keep the full 11-row development sheet above, and write a separate
    # 1536x1872 upload artifact without the optional 16-direction gaze rows.
    codex_upload = sheet.crop((0, 0, sheet.width, CELL_HEIGHT * 9))
    codex_upload.save(CODEX_UPLOAD_PATH, "WEBP", lossless=True, quality=100, method=6, exact=True)
    diagnostic = Image.new("RGBA", sheet.size, (31, 31, 31, 255))
    diagnostic.alpha_composite(sheet)
    diagnostic.convert("RGB").save(DIAGNOSTIC_PATH, "JPEG", quality=94, subsampling=0)

    for name, frames, duration_ms in standard_rows:
        save_animation_preview(name, frames, duration_ms)
    save_all_actions_preview(standard_rows)

    gaze_sheet = Image.new("RGBA", (CELL_WIDTH * 8, CELL_HEIGHT * 2), (0, 0, 0, 0))
    for index, frame in enumerate(gaze_frames):
        gaze_sheet.alpha_composite(frame, ((index % 8) * CELL_WIDTH, (index // 8) * CELL_HEIGHT))
    gaze_sheet.save(ANIMATION_DIR / "gaze-directions.png", optimize=True)

    debug_manifest["output"] = {
        "spritesheet": str(output_path),
        "codex_upload": str(CODEX_UPLOAD_PATH),
        "size": sheet.size,
        "cell": (CELL_WIDTH, CELL_HEIGHT),
        "rows": len(all_rows),
        "frames_per_row": FRAME_COUNT,
    }
    (ANIMATION_DIR / "rig-debug.json").write_text(
        json.dumps(debug_manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Wrote {output_path}")
    print(f"Size: {sheet.width}x{sheet.height}")
    print(f"Rows: {len(all_rows)}, frames per row: {FRAME_COUNT}")
    print(f"Mode: {sheet.mode}, alpha bbox: {sheet.getchannel('A').getbbox()}")


if __name__ == "__main__":
    build()
