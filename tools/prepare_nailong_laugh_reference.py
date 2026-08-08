from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "assets" / "nailong" / "rig-v3" / "laugh-reference"
CELL_SIZE = (192, 208)
SOURCE_FRAME_INDICES = (0, 15, 38, 64, 71, 86, 96, 105)


def largest_component(mask: np.ndarray) -> np.ndarray:
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    if count <= 1:
        raise ValueError("No foreground component found in reference frame")
    label = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    component = np.where(labels == label, 255, 0).astype(np.uint8)

    # Keep enclosed light details such as teeth and the cream belly opaque.
    flood = component.copy()
    padded = cv2.copyMakeBorder(flood, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    fill_mask = np.zeros((padded.shape[0] + 2, padded.shape[1] + 2), np.uint8)
    cv2.floodFill(padded, fill_mask, (0, 0), 255)
    holes = cv2.bitwise_not(padded)[1:-1, 1:-1]
    hole_count, hole_labels, hole_stats, _ = cv2.connectedComponentsWithStats(holes, 8)
    small_holes = np.zeros_like(component)
    for hole_label in range(1, hole_count):
        if hole_stats[hole_label, cv2.CC_STAT_AREA] <= 2500:
            small_holes[hole_labels == hole_label] = 255
    component = cv2.bitwise_or(component, small_holes)
    return cv2.morphologyEx(component, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))


def cutout_character(frame: np.ndarray) -> Image.Image:
    # The useful animation occupies the white upper panel of the phone recording.
    crop = frame[78:820]
    rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
    border = np.concatenate(
        (rgb[:20].reshape(-1, 3), rgb[-20:].reshape(-1, 3), rgb[:, :12].reshape(-1, 3), rgb[:, -12:].reshape(-1, 3)),
        axis=0,
    )
    # The phone recording has a slightly uneven white/gray panel, so color
    # saturation is more reliable than distance from a single white sample.
    # The dark mouth/hands/feet are included by the value clause and remain
    # connected to the saturated yellow body.
    _ = np.median(border, axis=0)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    saturation = hsv[:, :, 1]
    value = hsv[:, :, 2]
    rough = np.where(saturation >= 18, 255, 0).astype(np.uint8)
    rough[:, :8] = 0
    rough[:, -8:] = 0
    component = largest_component(rough)

    ys, _ = np.nonzero(component)
    if len(ys):
        floor_start = int(ys.min() + (ys.max() - ys.min()) * 0.82)
        floor_like = (saturation < 48) & (value > 165)
        floor_like[:floor_start] = False
        component[floor_like] = 0
        component = largest_component(component)

    # Feather only the silhouette edge. Interior whites remain fully opaque.
    alpha = cv2.GaussianBlur(component, (0, 0), 0.85)
    alpha[component >= 255] = 255
    rgba = np.dstack((rgb, alpha))
    image = Image.fromarray(rgba, "RGBA")
    bbox = image.getchannel("A").point(lambda value: 255 if value >= 16 else 0).getbbox()
    if bbox is None:
        raise ValueError("Reference frame produced an empty character")
    return image.crop(bbox)


def foot_anchor(image: Image.Image) -> tuple[float, float]:
    alpha = np.asarray(image.getchannel("A"))
    ys, xs = np.nonzero(alpha >= 96)
    if len(xs) == 0:
        raise ValueError("Cannot find foot anchor on an empty cutout")
    bottom = int(ys.max())
    foot_xs = xs[ys >= bottom - max(5, round(image.height * 0.035))]
    return float(np.median(foot_xs)), float(bottom)


def normalize_frames(subjects: list[Image.Image]) -> list[Image.Image]:
    max_width = max(image.width for image in subjects)
    max_height = max(image.height for image in subjects)
    scale = min(178 / max_width, 198 / max_height)

    normalized: list[Image.Image] = []
    for subject in subjects:
        size = (max(1, round(subject.width * scale)), max(1, round(subject.height * scale)))
        resized = subject.resize(size, Image.Resampling.LANCZOS)
        foot_x, foot_y = foot_anchor(resized)
        x = round(96 - foot_x)
        y = round(202 - foot_y)
        frame = Image.new("RGBA", CELL_SIZE, (0, 0, 0, 0))
        frame.alpha_composite(resized, (x, y))
        normalized.append(frame)
    return normalized


def extract(video_path: Path, output_dir: Path) -> None:
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise FileNotFoundError(f"Unable to open reference video: {video_path}")

    subjects: list[Image.Image] = []
    try:
        for index in SOURCE_FRAME_INDICES:
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = capture.read()
            if not ok:
                raise ValueError(f"Unable to read reference frame {index}")
            subjects.append(cutout_character(frame))
    finally:
        capture.release()

    frames = normalize_frames(subjects)
    output_dir.mkdir(parents=True, exist_ok=True)
    for index, frame in enumerate(frames):
        frame.save(output_dir / f"{index:02d}.png", optimize=True)

    strip = Image.new("RGBA", (CELL_SIZE[0] * len(frames), CELL_SIZE[1]), (0, 0, 0, 0))
    for index, frame in enumerate(frames):
        strip.alpha_composite(frame, (CELL_SIZE[0] * index, 0))
    strip.save(output_dir / "contact-sheet.png", optimize=True)
    (output_dir / "source.txt").write_text(
        f"video={video_path}\nframes={','.join(map(str, SOURCE_FRAME_INDICES))}\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(frames)} stabilized laughter frames to {output_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract stabilized Nailong laughter poses from a reference video")
    parser.add_argument("video", type=Path, help="Path to the laughter reference MP4")
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    extract(args.video, args.output)


if __name__ == "__main__":
    main()
