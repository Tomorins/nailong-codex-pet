from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "nailong" / "previews-final" / "08-running-suit-coding.png"
OUTPUT_DIR = ROOT / "assets" / "nailong" / "rig-v3" / "suit"
WAITING_SOURCE = ROOT / "assets" / "nailong" / "previews-final" / "07-waiting.png"
WAITING_OUTPUT_DIR = ROOT / "assets" / "nailong" / "rig-v3" / "waiting"


def feathered_ellipse(size: tuple[int, int], box: tuple[int, int, int, int]) -> Image.Image:
    mask = Image.new("L", size, 0)
    from PIL import ImageDraw

    ImageDraw.Draw(mask).ellipse(box, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(0.65))


def masked_layer(source: Image.Image, mask: Image.Image) -> Image.Image:
    layer = source.copy()
    alpha = Image.fromarray(
        np.minimum(np.asarray(source.getchannel("A")), np.asarray(mask)).astype(np.uint8),
        "L",
    )
    layer.putalpha(alpha)
    return layer


def prepare() -> None:
    source = Image.open(SOURCE).convert("RGBA")
    left_mask = feathered_ellipse(source.size, (59, 98, 86, 122))
    right_mask = feathered_ellipse(source.size, (78, 97, 107, 122))
    combined = Image.fromarray(
        np.maximum(np.asarray(left_mask), np.asarray(right_mask)).astype(np.uint8),
        "L",
    )

    rgba = np.asarray(source)
    rgb_bgr = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2BGR)
    inpaint_mask = np.where(np.asarray(combined) >= 24, 255, 0).astype(np.uint8)
    inpaint_mask = cv2.dilate(inpaint_mask, np.ones((3, 3), np.uint8), iterations=1)
    repaired = cv2.inpaint(rgb_bgr, inpaint_mask, 4, cv2.INPAINT_TELEA)
    repaired_rgb = cv2.cvtColor(repaired, cv2.COLOR_BGR2RGB)
    base = Image.fromarray(np.dstack((repaired_rgb, rgba[:, :, 3])), "RGBA")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    base.save(OUTPUT_DIR / "base-without-hands.png", optimize=True)
    masked_layer(source, left_mask).save(OUTPUT_DIR / "left-hand.png", optimize=True)
    masked_layer(source, right_mask).save(OUTPUT_DIR / "right-hand.png", optimize=True)
    source.save(OUTPUT_DIR / "source.png", optimize=True)

    waiting = Image.open(WAITING_SOURCE).convert("RGBA")
    chin_hand_mask = feathered_ellipse(waiting.size, (55, 38, 83, 68))
    waiting_rgba = np.asarray(waiting)
    waiting_bgr = cv2.cvtColor(waiting_rgba[:, :, :3], cv2.COLOR_RGB2BGR)
    waiting_inpaint_mask = np.where(np.asarray(chin_hand_mask) >= 24, 255, 0).astype(np.uint8)
    waiting_inpaint_mask = cv2.dilate(waiting_inpaint_mask, np.ones((3, 3), np.uint8), iterations=1)
    waiting_repaired = cv2.inpaint(waiting_bgr, waiting_inpaint_mask, 4, cv2.INPAINT_TELEA)
    waiting_repaired_rgb = cv2.cvtColor(waiting_repaired, cv2.COLOR_BGR2RGB)
    waiting_base = Image.fromarray(
        np.dstack((waiting_repaired_rgb, waiting_rgba[:, :, 3])),
        "RGBA",
    )
    WAITING_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    waiting_base.save(WAITING_OUTPUT_DIR / "base-without-chin-hand.png", optimize=True)
    masked_layer(waiting, chin_hand_mask).save(WAITING_OUTPUT_DIR / "chin-hand.png", optimize=True)
    waiting.save(WAITING_OUTPUT_DIR / "source.png", optimize=True)

    print(f"Prepared fixed suit typing layers in {OUTPUT_DIR}")
    print(f"Prepared fixed thinking layers in {WAITING_OUTPUT_DIR}")


if __name__ == "__main__":
    prepare()
