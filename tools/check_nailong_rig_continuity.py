from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageFilter


ROOT = Path(__file__).resolve().parents[1]
SHEET_PATH = ROOT / "output" / "nailong" / "spritesheet.webp"
DEBUG_PATH = ROOT / "assets" / "nailong" / "animations-rigged" / "rig-debug.json"
CELL_WIDTH = 192
CELL_HEIGHT = 208


def cell(sheet: Image.Image, row: int, column: int) -> Image.Image:
    return sheet.crop(
        (
            column * CELL_WIDTH,
            row * CELL_HEIGHT,
            (column + 1) * CELL_WIDTH,
            (row + 1) * CELL_HEIGHT,
        )
    )


def alpha_metrics(image: Image.Image) -> dict[str, float]:
    alpha = np.asarray(image.getchannel("A"))
    ys, xs = np.nonzero(alpha >= 20)
    if len(xs) == 0:
        raise AssertionError("Encountered an empty animation cell")
    return {
        "width": float(xs.max() - xs.min() + 1),
        "height": float(ys.max() - ys.min() + 1),
        "center_x": float(xs.mean()),
        "center_y": float(ys.mean()),
        "area": float(len(xs)),
        "bottom": float(ys.max()),
    }


def changed_pixels(first: Image.Image, second: Image.Image) -> int:
    difference = ImageChops.difference(first, second)
    return sum(1 for pixel in difference.getdata() if pixel != (0, 0, 0, 0))


def align_bbox_origin(image: Image.Image) -> np.ndarray:
    rgba = np.asarray(image)
    visible = rgba[:, :, 3] >= 20
    ys, xs = np.nonzero(visible)
    if len(xs) == 0:
        raise AssertionError("Cannot align an empty frame")
    crop = rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    aligned = np.zeros_like(rgba)
    aligned[: crop.shape[0], : crop.shape[1]] = crop
    return aligned


def visual_distance(first: np.ndarray, second: np.ndarray) -> float:
    union = (first[:, :, 3] >= 20) | (second[:, :, 3] >= 20)
    if not union.any():
        return 0.0
    delta = np.abs(first.astype(np.int16) - second.astype(np.int16))
    return float(delta[union].mean() / 255.0)


def upper_pale_edge_pixels(image: Image.Image) -> int:
    rgba = np.asarray(image)
    visible = rgba[:, :, 3] >= 24
    ys, xs = np.nonzero(visible)
    if len(xs) == 0:
        return 0
    eroded = np.asarray(
        Image.fromarray(np.where(visible, 255, 0).astype(np.uint8), "L").filter(
            ImageFilter.MinFilter(7)
        )
    ) >= 128
    edge = visible & ~eroded
    upper_limit = int(ys.min() + 0.60 * (ys.max() - ys.min() + 1))
    rows = np.indices(visible.shape)[0]
    rgb = rgba[:, :, :3].astype(np.int16)
    pale = (rgb.max(axis=2) - rgb.min(axis=2) < 60) & (rgb.max(axis=2) > 150)
    return int(np.count_nonzero(edge & (rows < upper_limit) & pale))


def action_motion_metrics(frames: list[Image.Image]) -> dict[str, float | int | list[int]]:
    aligned = [align_bbox_origin(frame) for frame in frames]
    distances = [
        visual_distance(aligned[index], aligned[(index + 1) % len(frames)])
        for index in range(len(frames))
    ]
    internal_median = float(np.median(distances[:-1]))
    alpha = [alpha_metrics(frame) for frame in frames]
    areas = np.asarray([metrics["area"] for metrics in alpha])
    return {
        "unique_frames": len({frame.tobytes() for frame in frames}),
        "aligned_unique_frames": len({frame.tobytes() for frame in aligned}),
        "aligned_motion_median": internal_median,
        "loop_seam_ratio": distances[-1] / internal_median if internal_median else 0.0,
        "bottom_range": int(max(item["bottom"] for item in alpha) - min(item["bottom"] for item in alpha)),
        "area_cv": float(areas.std() / areas.mean()),
        "center_x_range": float(max(item["center_x"] for item in alpha) - min(item["center_x"] for item in alpha)),
        "center_y_range": float(max(item["center_y"] for item in alpha) - min(item["center_y"] for item in alpha)),
        "upper_pale_edge_pixels": [upper_pale_edge_pixels(frame) for frame in frames],
    }


def assert_static_outside_roi(
    frames: list[Image.Image],
    roi: tuple[int, int, int, int],
    label: str,
) -> None:
    outside = Image.new("L", (CELL_WIDTH, CELL_HEIGHT), 255)
    from PIL import ImageDraw

    ImageDraw.Draw(outside).rectangle(roi, fill=0)
    reference = frames[0]
    for index, frame in enumerate(frames[1:], start=1):
        difference = ImageChops.difference(reference, frame)
        difference.putalpha(ImageChops.multiply(difference.getchannel("A"), outside))
        if difference.getbbox() is not None:
            raise AssertionError(f"{label} frame {index} changes pixels outside its articulated ROI")


def main() -> None:
    sheet = Image.open(SHEET_PATH).convert("RGBA")
    expected_size = (CELL_WIDTH * 8, CELL_HEIGHT * 11)
    if sheet.size != expected_size:
        raise AssertionError(f"Spritesheet must be {expected_size}, got {sheet.size}")

    rows = [[cell(sheet, row, column) for column in range(8)] for row in range(11)]
    for row_index, row in enumerate(rows):
        for column_index, frame in enumerate(row):
            metrics = alpha_metrics(frame)
            if metrics["bottom"] > CELL_HEIGHT - 1:
                raise AssertionError(f"Row {row_index} frame {column_index} exceeds its cell")

            rgba = np.asarray(frame)
            visible = rgba[:, :, 3] >= 32
            magenta = (
                (rgba[:, :, 0] >= 205)
                & (rgba[:, :, 1] <= 75)
                & (rgba[:, :, 2] >= 180)
                & visible
            )
            if int(magenta.sum()) > 2:
                raise AssertionError(f"Row {row_index} frame {column_index} contains chroma spill")

    for index in range(8):
        if changed_pixels(rows[3][index], rows[4][index]) != 0:
            raise AssertionError(f"Laugh rows 3 and 4 differ at frame {index}")
        mirrored = rows[1][index].transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if changed_pixels(rows[2][index], mirrored) != 0:
            raise AssertionError(f"Left run is not an exact mirror at frame {index}")

    run_metrics = [alpha_metrics(frame) for frame in rows[1]]
    run_center_x = np.array([metrics["center_x"] for metrics in run_metrics])
    run_center_y = np.array([metrics["center_y"] for metrics in run_metrics])
    run_area = np.array([metrics["area"] for metrics in run_metrics])
    run_centers = np.column_stack((run_center_x, run_center_y))
    adjacent = [
        float(np.linalg.norm(run_centers[(index + 1) % 8] - run_centers[index]))
        for index in range(8)
    ]
    if float(run_center_x.max() - run_center_x.min()) > 5.0:
        raise AssertionError("Run torso drifts too far horizontally inside the cell")
    if max(adjacent) > 5.5:
        raise AssertionError("Run cycle contains a visible whole-character position jump")
    area_cv = float(run_area.std() / run_area.mean())
    if area_cv > 0.06:
        raise AssertionError("Run character area changes too much between AI-integrated frames")

    laugh_bottoms = [alpha_metrics(frame)["bottom"] for frame in rows[3]]
    if max(laugh_bottoms) - min(laugh_bottoms) > 1:
        raise AssertionError("Laughter reference feet are not locked to the ground")

    # The suit scenes intentionally retain one integrated master with only the
    # hands moving. Idle, failed and waiting now use complete AI-integrated
    # action sheets so their shoulders, torso, head and limbs can all move.
    assert_static_outside_roi(rows[7], (52, 89, 113, 126), "coding")
    assert_static_outside_roi(rows[8], (52, 89, 113, 126), "review")

    motion = {
        "idle": action_motion_metrics(rows[0]),
        "failed": action_motion_metrics(rows[5]),
        "waiting": action_motion_metrics(rows[6]),
    }
    minimum_motion = {"idle": 0.008, "failed": 0.025, "waiting": 0.008}
    maximum_area_cv = {"idle": 0.04, "failed": 0.06, "waiting": 0.03}
    for action, metrics in motion.items():
        if metrics["unique_frames"] < 8:
            raise AssertionError(f"{action} contains repeated animation frames")
        if metrics["aligned_unique_frames"] < 6:
            raise AssertionError(f"{action} is mostly whole-frame translation instead of pose motion")
        if metrics["aligned_motion_median"] < minimum_motion[action]:
            raise AssertionError(f"{action} has too little articulated motion")
        if metrics["bottom_range"] > 1:
            raise AssertionError(f"{action} feet drift vertically across the ground line")
        if metrics["area_cv"] > maximum_area_cv[action]:
            raise AssertionError(f"{action} character volume changes too much between frames")

        halo_counts = list(metrics["upper_pale_edge_pixels"])
        if action == "failed":
            # Frame 5 intentionally contains a small pale sigh puff.
            halo_counts.pop(5)
        if max(halo_counts) > 20:
            raise AssertionError(f"{action} contains a visible pale extraction halo")

    for action in ("idle", "waiting"):
        if motion[action]["loop_seam_ratio"] > 1.8:
            raise AssertionError(f"{action} loop has a visible last-to-first jump")
        if motion[action]["center_x_range"] > 4.0 or motion[action]["center_y_range"] > 4.0:
            raise AssertionError(f"{action} whole character drifts too far inside the cell")

    debug = json.loads(DEBUG_PATH.read_text(encoding="utf-8"))
    if debug.get("architecture") != "integrated-ai-action-sheets-v4":
        raise AssertionError("Unexpected animation architecture in rig debug manifest")
    actions = debug["actions"]
    for action in ("idle", "running-right", "failed", "waiting"):
        if not all(frame.get("seamless_full_character") for frame in actions[action]):
            raise AssertionError(f"{action} was not produced from integrated full-character passes")
    if not all(frame.get("three_quarter_depth") for frame in actions["running-right"]):
        raise AssertionError("Walk cycle does not record the required near/far leg depth")

    report = {
        "spritesheet": str(SHEET_PATH),
        "size": sheet.size,
        "laugh_rows_pixel_identical": True,
        "left_run_exact_mirror": True,
        "run_center_x_range": round(float(run_center_x.max() - run_center_x.min()), 3),
        "run_max_adjacent_centroid_delta": round(max(adjacent), 3),
        "run_area_cv": round(area_cv, 4),
        "laugh_foot_bottom_range": round(max(laugh_bottoms) - min(laugh_bottoms), 3),
        "v4_action_motion": {
            action: {
                key: round(value, 4) if isinstance(value, float) else value
                for key, value in metrics.items()
            }
            for action, metrics in motion.items()
        },
        "integrated_full_character_actions": True,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
