from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "nailong" / "rig-v3" / "run-ai-integrated-v2.png"
OUTPUT_DIR = ROOT / "assets" / "nailong" / "rig-v3" / "run-ai-frames"
CELL_SIZE = (192, 208)


def boundaries(length: int, count: int) -> list[int]:
    return [round(index * length / count) for index in range(count + 1)]


def keep_largest(image: Image.Image) -> Image.Image:
    rgba = np.asarray(image).copy()
    binary = np.where(rgba[:, :, 3] >= 12, 255, 0).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    if count <= 1:
        return image
    label = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    rgba[labels != label, 3] = 0
    return Image.fromarray(rgba, "RGBA")


def tight_crop(image: Image.Image) -> Image.Image:
    image = keep_largest(image)
    bbox = image.getchannel("A").point(lambda value: 255 if value >= 12 else 0).getbbox()
    if bbox is None:
        raise ValueError("Empty AI run frame")
    return image.crop(bbox)


def torso_center_x(image: Image.Image) -> float:
    alpha = np.asarray(image.getchannel("A"))
    ys, xs = np.nonzero(alpha >= 64)
    if len(xs) == 0:
        raise ValueError("Cannot align an empty frame")
    cutoff = int(ys.min() + (ys.max() - ys.min()) * 0.72)
    torso_xs = xs[ys <= cutoff]
    return float(np.median(torso_xs if len(torso_xs) else xs))


def extract(source_path: Path = SOURCE, output_dir: Path = OUTPUT_DIR) -> None:
    sheet = Image.open(source_path).convert("RGBA")
    xs = boundaries(sheet.width, 4)
    ys = boundaries(sheet.height, 2)
    subjects: list[Image.Image] = []
    for index in range(8):
        row, column = divmod(index, 4)
        subjects.append(tight_crop(sheet.crop((xs[column], ys[row], xs[column + 1], ys[row + 1]))))

    max_width = max(subject.width for subject in subjects)
    max_height = max(subject.height for subject in subjects)
    scale = min(182 / max_width, 198 / max_height)

    frames: list[Image.Image] = []
    output_dir.mkdir(parents=True, exist_ok=True)
    for index, subject in enumerate(subjects):
        size = (max(1, round(subject.width * scale)), max(1, round(subject.height * scale)))
        resized = subject.resize(size, Image.Resampling.LANCZOS)
        alpha_bbox = resized.getchannel("A").point(lambda value: 255 if value >= 12 else 0).getbbox()
        if alpha_bbox is None:
            raise ValueError(f"AI run frame {index} became empty")
        x = round(96 - torso_center_x(resized))
        y = round(202 - (alpha_bbox[3] - 1))
        frame = Image.new("RGBA", CELL_SIZE, (0, 0, 0, 0))
        frame.alpha_composite(resized, (x, y))
        frame.save(output_dir / f"{index:02d}.png", optimize=True)
        frames.append(frame)

    contact = Image.new("RGBA", (CELL_SIZE[0] * 4, CELL_SIZE[1] * 2), (26, 26, 26, 255))
    for index, frame in enumerate(frames):
        row, column = divmod(index, 4)
        contact.alpha_composite(frame, (column * CELL_SIZE[0], row * CELL_SIZE[1]))
    contact.save(output_dir / "contact-sheet.png", optimize=True)
    print(f"Extracted 8 integrated AI gait frames to {output_dir}")


if __name__ == "__main__":
    extract()
