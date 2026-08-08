from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
RIG_DIR = ROOT / "assets" / "nailong" / "rig-v4"
CELL_SIZE = (192, 208)
FRAME_COUNT = 8


@dataclass(frozen=True)
class ActionSpec:
    source: Path
    output_dir: Path
    horizontal_anchor: str
    max_width: int = 182
    max_height: int = 198


ACTION_SPECS = {
    "walk": ActionSpec(
        RIG_DIR / "walk-ai-integrated.png",
        RIG_DIR / "walk-frames",
        "torso",
    ),
    "idle": ActionSpec(
        RIG_DIR / "idle-ai-integrated.png",
        RIG_DIR / "idle-frames",
        "feet",
    ),
    "failed": ActionSpec(
        RIG_DIR / "failed-ai-integrated.png",
        RIG_DIR / "failed-frames",
        "feet",
    ),
    "waiting": ActionSpec(
        RIG_DIR / "waiting-ai-integrated.png",
        RIG_DIR / "waiting-frames",
        "feet",
    ),
}


def boundaries(length: int, count: int) -> list[int]:
    return [round(index * length / count) for index in range(count + 1)]


def component_masks(image: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    alpha = np.asarray(image.getchannel("A"))
    binary = np.where(alpha >= 12, 255, 0).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    if count <= 1:
        raise ValueError("AI action cell is empty")

    areas = stats[1:, cv2.CC_STAT_AREA]
    largest_label = 1 + int(np.argmax(areas))
    largest_area = int(stats[largest_label, cv2.CC_STAT_AREA])
    keep = labels == largest_label

    # Preserve small intentional effects such as the failed-action sigh puff,
    # while dropping isolated chroma-key crumbs.
    for label in range(1, count):
        if label == largest_label:
            continue
        area = int(stats[label, cv2.CC_STAT_AREA])
        if area >= max(48, round(largest_area * 0.0015)):
            keep |= labels == label
    return keep, labels == largest_label


def clean_and_crop(image: Image.Image) -> tuple[Image.Image, tuple[int, int, int, int]]:
    keep, largest = component_masks(image)
    rgba = np.asarray(image).copy()
    rgba[~keep, 3] = 0
    ys, xs = np.nonzero(keep)
    if len(xs) == 0:
        raise ValueError("AI action cell became empty after cleanup")
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)

    largest_ys, largest_xs = np.nonzero(largest)
    largest_box = (
        int(largest_xs.min()) - box[0],
        int(largest_ys.min()) - box[1],
        int(largest_xs.max()) + 1 - box[0],
        int(largest_ys.max()) + 1 - box[1],
    )
    return Image.fromarray(rgba, "RGBA").crop(box), largest_box


def mask_bbox(image: Image.Image) -> tuple[int, int, int, int]:
    alpha = np.asarray(image.getchannel("A"))
    ys, xs = np.nonzero(alpha >= 12)
    if len(xs) == 0:
        raise ValueError("Cannot measure an empty action frame")
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def largest_component_mask(image: Image.Image) -> np.ndarray:
    _, largest = component_masks(image)
    return largest


def anchor_x(image: Image.Image, mode: str) -> float:
    mask = largest_component_mask(image)
    ys, xs = np.nonzero(mask)
    y_min = int(ys.min())
    y_max = int(ys.max())
    if mode == "torso":
        cutoff = y_min + round((y_max - y_min) * 0.70)
        selected = xs[ys <= cutoff]
    elif mode == "feet":
        cutoff = y_min + round((y_max - y_min) * 0.78)
        selected = xs[ys >= cutoff]
    else:
        raise ValueError(f"Unknown horizontal anchor mode: {mode}")
    return float(np.median(selected if len(selected) else xs))


def extract_action(name: str, spec: ActionSpec) -> dict[str, object]:
    sheet = Image.open(spec.source).convert("RGBA")
    xs = boundaries(sheet.width, 4)
    ys = boundaries(sheet.height, 2)
    subjects: list[Image.Image] = []
    largest_boxes: list[tuple[int, int, int, int]] = []
    for index in range(FRAME_COUNT):
        row, column = divmod(index, 4)
        subject, largest_box = clean_and_crop(
            sheet.crop((xs[column], ys[row], xs[column + 1], ys[row + 1]))
        )
        subjects.append(subject)
        largest_boxes.append(largest_box)

    max_character_width = max(box[2] - box[0] for box in largest_boxes)
    max_character_height = max(box[3] - box[1] for box in largest_boxes)
    scale = min(spec.max_width / max_character_width, spec.max_height / max_character_height)

    spec.output_dir.mkdir(parents=True, exist_ok=True)
    frames: list[Image.Image] = []
    frame_metrics: list[dict[str, object]] = []
    for index, subject in enumerate(subjects):
        size = (
            max(1, round(subject.width * scale)),
            max(1, round(subject.height * scale)),
        )
        resized = subject.resize(size, Image.Resampling.LANCZOS)
        character_box = mask_bbox(Image.fromarray(
            np.dstack((
                np.zeros(resized.size[::-1] + (3,), dtype=np.uint8),
                np.where(largest_component_mask(resized), 255, 0).astype(np.uint8),
            )),
            "RGBA",
        ))
        x = round(CELL_SIZE[0] / 2 - anchor_x(resized, spec.horizontal_anchor))
        y = 202 - (character_box[3] - 1)
        frame = Image.new("RGBA", CELL_SIZE, (0, 0, 0, 0))
        frame.alpha_composite(resized, (x, y))
        frame.save(spec.output_dir / f"{index:02d}.png", optimize=True)
        frames.append(frame)
        frame_metrics.append(
            {
                "frame": index,
                "source_cell": [index % 4, index // 4],
                "paste": [x, y],
                "character_box": list(character_box),
            }
        )

    contact = Image.new(
        "RGBA",
        (CELL_SIZE[0] * 4, CELL_SIZE[1] * 2),
        (26, 26, 26, 255),
    )
    for index, frame in enumerate(frames):
        row, column = divmod(index, 4)
        contact.alpha_composite(frame, (column * CELL_SIZE[0], row * CELL_SIZE[1]))
    contact.save(spec.output_dir / "contact-sheet.png", optimize=True)

    return {
        "action": name,
        "source": str(spec.source),
        "output_dir": str(spec.output_dir),
        "sheet_size": list(sheet.size),
        "common_scale": scale,
        "horizontal_anchor": spec.horizontal_anchor,
        "frames": frame_metrics,
    }


def main() -> None:
    manifest = {
        name: extract_action(name, spec)
        for name, spec in ACTION_SPECS.items()
    }
    (RIG_DIR / "extraction-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
