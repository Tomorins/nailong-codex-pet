from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "assets" / "nailong" / "keyframes-real"
OUTPUT_DIR = ROOT / "assets" / "nailong" / "frames-real"
QA_DIR = ROOT / "assets" / "nailong" / "animations-real"

CELL_SIZE = (192, 208)
GRID_COLUMNS = 4
GRID_ROWS = 2

ACTIONS = (
    "idle",
    "running-right",
    "laugh",
    "failed",
    "waiting",
    "coding",
    "review",
)


def split_sheet(sheet: Image.Image) -> list[Image.Image]:
    frames: list[Image.Image] = []
    for index in range(GRID_COLUMNS * GRID_ROWS):
        row, column = divmod(index, GRID_COLUMNS)
        left = round(column * sheet.width / GRID_COLUMNS)
        right = round((column + 1) * sheet.width / GRID_COLUMNS)
        top = round(row * sheet.height / GRID_ROWS)
        bottom = round((row + 1) * sheet.height / GRID_ROWS)
        frames.append(sheet.crop((left, top, right, bottom)))
    return frames


def remove_low_alpha(image: Image.Image) -> Image.Image:
    cleaned = image.copy()
    mask = cleaned.getchannel("A").point(lambda value: 255 if value <= 12 else 0)
    cleaned.paste((0, 0, 0, 0), mask=mask)
    return cleaned


def largest_component(image: Image.Image, threshold: int = 12) -> list[tuple[int, int]]:
    alpha = image.getchannel("A")
    width, height = alpha.size
    active = {
        (x, y)
        for y in range(height)
        for x in range(width)
        if alpha.getpixel((x, y)) >= threshold
    }
    largest: list[tuple[int, int]] = []
    while active:
        start = active.pop()
        stack = [start]
        component = [start]
        while stack:
            x, y = stack.pop()
            for neighbor in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if neighbor in active:
                    active.remove(neighbor)
                    stack.append(neighbor)
                    component.append(neighbor)
        if len(component) > len(largest):
            largest = component
    if not largest:
        raise ValueError("No visible component found")
    return largest


def largest_component_bbox(image: Image.Image, threshold: int = 12) -> tuple[int, int, int, int]:
    largest = largest_component(image, threshold)
    xs = [point[0] for point in largest]
    ys = [point[1] for point in largest]
    return min(xs), min(ys), max(xs) + 1, max(ys) + 1


def keep_largest_component(image: Image.Image) -> Image.Image:
    component = largest_component(image)
    mask = Image.new("L", image.size, 0)
    mask_pixels = mask.load()
    for x, y in component:
        mask_pixels[x, y] = 255
    cleaned = image.copy()
    original_alpha = cleaned.getchannel("A")
    cleaned.putalpha(Image.composite(original_alpha, Image.new("L", image.size, 0), mask))
    return cleaned


def normalize_frames(action: str, frames: list[Image.Image]) -> list[Image.Image]:
    boxes: list[tuple[int, int, int, int]] = []
    for index, frame in enumerate(frames):
        if action not in {"coding", "review"}:
            frames[index] = keep_largest_component(frame)
            frame = frames[index]
        box = frame.getchannel("A").getbbox()
        if box is None:
            raise ValueError(f"{action} frame {index} is empty")
        boxes.append(box)

    max_width = max(box[2] - box[0] for box in boxes)
    max_height = max(box[3] - box[1] for box in boxes)
    target_width = 188 if action in {"coding", "review"} else 182
    target_height = 194
    scale = min(target_width / max_width, target_height / max_height)

    normalized: list[Image.Image] = []
    for frame, box in zip(frames, boxes):
        subject = frame.crop(box)
        size = (
            max(1, round(subject.width * scale)),
            max(1, round(subject.height * scale)),
        )
        subject = subject.resize(size, Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", CELL_SIZE, (0, 0, 0, 0))
        x = (CELL_SIZE[0] - subject.width) // 2
        y = 200 - subject.height
        canvas.alpha_composite(subject, (x, y))
        normalized.append(remove_low_alpha(canvas))
    return normalized


def save_qa(action: str, frames: list[Image.Image]) -> None:
    sheet = Image.new("RGBA", (CELL_SIZE[0] * 4, CELL_SIZE[1] * 2), (0, 0, 0, 0))
    gif_frames: list[Image.Image] = []
    for index, frame in enumerate(frames):
        sheet.alpha_composite(frame, ((index % 4) * CELL_SIZE[0], (index // 4) * CELL_SIZE[1]))
        background = Image.new("RGBA", CELL_SIZE, (246, 244, 240, 255))
        background.alpha_composite(frame)
        gif_frames.append(background.convert("RGB"))
    sheet.save(QA_DIR / f"{action}-frames.png", optimize=True)
    gif_frames[0].save(
        QA_DIR / f"{action}.gif",
        save_all=True,
        append_images=gif_frames[1:],
        duration=120,
        loop=0,
        optimize=False,
    )


def extract() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    for action in ACTIONS:
        with Image.open(SOURCE_DIR / f"{action}.png") as source:
            frames = [remove_low_alpha(frame.convert("RGBA")) for frame in split_sheet(source.convert("RGBA"))]
        frames = normalize_frames(action, frames)
        action_dir = OUTPUT_DIR / action
        action_dir.mkdir(parents=True, exist_ok=True)
        for index, frame in enumerate(frames):
            frame.save(action_dir / f"{index:02d}.png", optimize=True)
        save_qa(action, frames)
        print(f"{action}: {len(frames)} frames")

    right_frames = [Image.open(OUTPUT_DIR / "running-right" / f"{index:02d}.png").convert("RGBA") for index in range(8)]
    left_dir = OUTPUT_DIR / "running-left"
    left_dir.mkdir(parents=True, exist_ok=True)
    left_frames = [ImageOps.mirror(frame) for frame in right_frames]
    for index, frame in enumerate(left_frames):
        frame.save(left_dir / f"{index:02d}.png", optimize=True)
    save_qa("running-left", left_frames)
    print("running-left: 8 mirrored real frames")


if __name__ == "__main__":
    extract()
