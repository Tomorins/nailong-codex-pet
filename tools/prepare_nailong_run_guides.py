from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from nailong_rig import PartAtlas, _compose, _part_layer


ROOT = Path(__file__).resolve().parents[1]
RIG_DIR = ROOT / "assets" / "nailong" / "rig-v3"
LOWER_BODY_PATH = RIG_DIR / "run-lowerbody-guide.png"
OUTPUT_DIR = RIG_DIR / "run-ai-guides"
CELL_SIZE = (192, 208)


def grid_boundaries(length: int, count: int) -> list[int]:
    return [round(index * length / count) for index in range(count + 1)]


def fit_lower_body(image: Image.Image) -> Image.Image:
    bbox = image.getchannel("A").point(lambda value: 255 if value >= 16 else 0).getbbox()
    if bbox is None:
        raise ValueError("Empty lower-body guide cell")
    subject = image.crop(bbox)
    scale = min(116 / subject.width, 134 / subject.height)
    size = (max(1, round(subject.width * scale)), max(1, round(subject.height * scale)))
    subject = subject.resize(size, Image.Resampling.LANCZOS)
    frame = Image.new("RGBA", CELL_SIZE, (0, 0, 0, 0))
    frame.alpha_composite(subject, (round(96 - subject.width / 2), 203 - subject.height))
    alpha = np.asarray(frame.getchannel("A")).copy()
    alpha[:124] = 0
    for y in range(124, 145):
        alpha[y] = (alpha[y].astype(np.float32) * ((y - 124) / 21)).astype(np.uint8)
    frame.putalpha(Image.fromarray(alpha, "L"))
    return frame


def keep_largest_component(image: Image.Image) -> Image.Image:
    rgba = np.asarray(image).copy()
    mask = np.where(rgba[:, :, 3] >= 12, 255, 0).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    if count <= 1:
        return image
    label = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    rgba[labels != label, 3] = 0
    return Image.fromarray(rgba, "RGBA")


def build() -> None:
    lower_sheet = Image.open(LOWER_BODY_PATH).convert("RGBA")
    xs = grid_boundaries(lower_sheet.width, 4)
    ys = grid_boundaries(lower_sheet.height, 2)
    lower_bodies: list[Image.Image] = []
    for index in range(8):
        row, column = divmod(index, 4)
        cell = lower_sheet.crop((xs[column], ys[row], xs[column + 1], ys[row + 1]))
        lower_bodies.append(fit_lower_body(cell))

    atlas = PartAtlas()
    arm_angles = (11, 6, 0, -7, -11, -6, 0, 7)
    body_angles = (-0.8, -0.3, 0.2, 0.6, 0.8, 0.3, -0.2, -0.6)
    frames: list[Image.Image] = []
    for index, lower_body in enumerate(lower_bodies):
        body = _part_layer(
            atlas.get("side_body"),
            148,
            (96, 158),
            body_angles[index],
            flip=True,
        )
        arm = _part_layer(
            atlas.get("arm_side_l"),
            74,
            (82, 84),
            arm_angles[index],
            flip=True,
            trim_top=0.09,
            feather_top=0.10,
        )
        upper = _compose([body, arm])
        frame = lower_body.copy()
        frame.alpha_composite(upper)
        frames.append(keep_largest_component(frame))

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for index, frame in enumerate(frames):
        frame.save(OUTPUT_DIR / f"{index:02d}.png", optimize=True)

    sheet = Image.new("RGBA", (CELL_SIZE[0] * 4, CELL_SIZE[1] * 2), (255, 0, 255, 255))
    for index, frame in enumerate(frames):
        row, column = divmod(index, 4)
        sheet.alpha_composite(frame, (column * CELL_SIZE[0], row * CELL_SIZE[1]))
    sheet = sheet.resize((sheet.width * 2, sheet.height * 2), Image.Resampling.LANCZOS)
    sheet.save(OUTPUT_DIR / "run-cycle-skeleton-guide.png", optimize=True)
    print(f"Wrote 8 full-character pose guides to {OUTPUT_DIR}")


if __name__ == "__main__":
    build()
