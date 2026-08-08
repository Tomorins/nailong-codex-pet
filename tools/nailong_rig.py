from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance


ROOT = Path(__file__).resolve().parents[1]
RIG_DIR = ROOT / "assets" / "nailong" / "rig-v3"
RIG_V4_DIR = ROOT / "assets" / "nailong" / "rig-v4"
ATLAS_PATH = RIG_DIR / "parts-atlas-v3.png"
LAUGH_DIR = RIG_DIR / "laugh-reference"
SUIT_DIR = RIG_DIR / "suit"
WAITING_DIR = RIG_DIR / "waiting"
RUN_AI_DIR = RIG_DIR / "run-ai-frames"
V4_ACTION_DIRS = {
    "idle": RIG_V4_DIR / "idle-frames",
    "walking-right": RIG_V4_DIR / "walk-frames",
    "failed": RIG_V4_DIR / "failed-frames",
    "waiting": RIG_V4_DIR / "waiting-frames",
}
INTEGRATED_IDLE_SOURCE = ROOT / "assets" / "nailong" / "character-turnaround-v2.png"
INTEGRATED_FAILED_SOURCE = ROOT / "assets" / "nailong" / "previews-final" / "06-failed.png"

CELL_WIDTH = 192
CELL_HEIGHT = 208
FRAME_COUNT = 8
SUPERSAMPLE = 4


@dataclass(frozen=True)
class PartSpec:
    box: tuple[int, int, int, int]
    pivot: tuple[float, float] = (0.5, 0.04)


@dataclass(frozen=True)
class Part:
    name: str
    image: Image.Image
    pivot: tuple[float, float]
    digest: str


PART_SPECS: dict[str, PartSpec] = {
    "front_body": PartSpec((80, 30, 415, 490), (0.5, 0.985)),
    "side_body": PartSpec((420, 30, 745, 490), (0.5, 0.985)),
    "arm_relaxed_l": PartSpec((745, 75, 955, 430), (0.78, 0.045)),
    "arm_relaxed_r": PartSpec((990, 75, 1195, 430), (0.22, 0.045)),
    "arm_bent_l": PartSpec((70, 440, 355, 785), (0.30, 0.045)),
    "arm_bent_r": PartSpec((420, 440, 700, 785), (0.66, 0.045)),
    "arm_side_l": PartSpec((735, 455, 965, 780), (0.83, 0.045)),
    "arm_side_r": PartSpec((990, 455, 1190, 780), (0.84, 0.045)),
    "leg_front_l": PartSpec((55, 755, 225, 1045), (0.64, 0.035)),
    "leg_front_r": PartSpec((230, 755, 405, 1045), (0.39, 0.035)),
    "leg_side_straight_l": PartSpec((415, 755, 610, 1045), (0.76, 0.035)),
    "leg_side_straight_r": PartSpec((605, 755, 785, 1045), (0.64, 0.035)),
    "leg_side_bent_l": PartSpec((770, 755, 975, 1045), (0.75, 0.035)),
    "leg_side_bent_r": PartSpec((985, 755, 1195, 1045), (0.66, 0.035)),
    "eye_closed_l": PartSpec((60, 1030, 245, 1225), (0.5, 0.5)),
    "eye_closed_r": PartSpec((245, 1030, 420, 1225), (0.5, 0.5)),
    "mouth_laugh": PartSpec((440, 1020, 720, 1235), (0.5, 0.5)),
    "mouth_neutral": PartSpec((745, 1020, 940, 1225), (0.5, 0.5)),
    "mouth_sad": PartSpec((980, 1020, 1185, 1225), (0.5, 0.5)),
}


def _threshold_bbox(image: Image.Image) -> tuple[int, int, int, int]:
    alpha = image.getchannel("A").point(lambda value: 255 if value >= 20 else 0)
    bbox = alpha.getbbox()
    if bbox is None:
        raise ValueError("Rig part is empty")
    return bbox


class PartAtlas:
    def __init__(self, path: Path = ATLAS_PATH) -> None:
        self.path = path
        self.image = Image.open(path).convert("RGBA")
        self._parts: dict[str, Part] = {}

    def get(self, name: str) -> Part:
        cached = self._parts.get(name)
        if cached is not None:
            return cached
        spec = PART_SPECS[name]
        crop = self.image.crop(spec.box)
        crop = crop.crop(_threshold_bbox(crop))
        digest = hashlib.sha256(crop.tobytes()).hexdigest()
        part = Part(name, crop, spec.pivot, digest)
        self._parts[name] = part
        return part

    def hashes(self) -> dict[str, str]:
        return {name: self.get(name).digest for name in PART_SPECS}


def _rotate_point(
    point: tuple[float, float],
    pivot: tuple[float, float],
    angle_degrees: float,
) -> tuple[float, float]:
    radians = math.radians(angle_degrees)
    cosine = math.cos(radians)
    sine = math.sin(radians)
    dx = point[0] - pivot[0]
    dy = point[1] - pivot[1]
    return (
        pivot[0] + cosine * dx + sine * dy,
        pivot[1] - sine * dx + cosine * dy,
    )


def _joint(
    point: tuple[float, float],
    body_root: tuple[float, float],
    root_offset: tuple[float, float],
    body_angle: float,
) -> tuple[float, float]:
    rotated = _rotate_point(point, body_root, body_angle)
    return rotated[0] + root_offset[0], rotated[1] + root_offset[1]


def _part_layer(
    part: Part,
    target_height: float,
    anchor: tuple[float, float],
    angle: float = 0.0,
    *,
    flip: bool = False,
    brightness: float = 1.0,
    pivot: tuple[float, float] | None = None,
    trim_top: float = 0.0,
    feather_top: float = 0.0,
) -> Image.Image:
    source = part.image.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if flip else part.image
    pivot_fraction = pivot or part.pivot
    if flip:
        pivot_fraction = (1.0 - pivot_fraction[0], pivot_fraction[1])

    if trim_top:
        original_height = source.height
        trim_pixels = min(original_height - 1, round(original_height * trim_top))
        source = source.crop((0, trim_pixels, source.width, source.height))
        pivot_y = (pivot_fraction[1] * original_height - trim_pixels) / source.height
        pivot_fraction = (pivot_fraction[0], max(0.0, pivot_y))

    height = max(1, round(target_height * SUPERSAMPLE))
    width = max(1, round(source.width * height / source.height))
    resized = source.resize((width, height), Image.Resampling.LANCZOS)
    if feather_top:
        feather_pixels = max(2, round(height * feather_top))
        gradient = Image.new("L", resized.size, 255)
        gradient_draw = ImageDraw.Draw(gradient)
        for y in range(feather_pixels):
            gradient_draw.line((0, y, width, y), fill=round(255 * y / feather_pixels))
        resized.putalpha(ImageChops.multiply(resized.getchannel("A"), gradient))
    if brightness != 1.0:
        alpha = resized.getchannel("A")
        rgb = ImageEnhance.Brightness(resized.convert("RGB")).enhance(brightness)
        resized = rgb.convert("RGBA")
        resized.putalpha(alpha)

    pivot_x = pivot_fraction[0] * width
    pivot_y = pivot_fraction[1] * height
    radius = math.ceil(
        math.hypot(max(pivot_x, width - pivot_x), max(pivot_y, height - pivot_y))
    ) + 8
    stage = Image.new("RGBA", (radius * 2, radius * 2), (0, 0, 0, 0))
    stage.alpha_composite(resized, (round(radius - pivot_x), round(radius - pivot_y)))
    if angle:
        stage = stage.rotate(angle, Image.Resampling.BICUBIC, expand=False)

    layer = Image.new(
        "RGBA",
        (CELL_WIDTH * SUPERSAMPLE, CELL_HEIGHT * SUPERSAMPLE),
        (0, 0, 0, 0),
    )
    x = round(anchor[0] * SUPERSAMPLE - radius)
    y = round(anchor[1] * SUPERSAMPLE - radius)
    layer.alpha_composite(stage, (x, y))
    return layer


def _downsample(image: Image.Image) -> Image.Image:
    image = image.resize((CELL_WIDTH, CELL_HEIGHT), Image.Resampling.LANCZOS)
    alpha = image.getchannel("A").point(lambda value: 0 if value <= 3 else value)
    image.putalpha(alpha)
    return image


def _compose(layers: list[Image.Image]) -> Image.Image:
    result = Image.new(
        "RGBA",
        (CELL_WIDTH * SUPERSAMPLE, CELL_HEIGHT * SUPERSAMPLE),
        (0, 0, 0, 0),
    )
    for layer in layers:
        result.alpha_composite(layer)
    return _downsample(result)


def _fit_full_subject(
    source: Image.Image,
    *,
    max_width: int = 142,
    max_height: int = 198,
    bottom: int = 203,
) -> Image.Image:
    bbox = source.getchannel("A").point(lambda value: 255 if value >= 12 else 0).getbbox()
    if bbox is None:
        raise ValueError("Cannot fit an empty integrated character")
    subject = source.crop(bbox)
    scale = min(max_width / subject.width, max_height / subject.height)
    size = (max(1, round(subject.width * scale)), max(1, round(subject.height * scale)))
    subject = subject.resize(size, Image.Resampling.LANCZOS)
    frame = Image.new("RGBA", (CELL_WIDTH, CELL_HEIGHT), (0, 0, 0, 0))
    frame.alpha_composite(subject, (round(96 - subject.width / 2), bottom - subject.height))
    return frame


def _translate_full_frame(source: Image.Image, offset: tuple[int, int]) -> Image.Image:
    frame = Image.new("RGBA", source.size, (0, 0, 0, 0))
    frame.alpha_composite(source, offset)
    return frame


FRONT_ROOT = (96.0, 159.0)
FRONT_JOINTS = {
    "shoulder_l": (57.0, 85.0),
    "shoulder_r": (135.0, 85.0),
    "hip_l": (78.0, 153.0),
    "hip_r": (114.0, 153.0),
    "eye_l": (81.0, 30.0),
    "eye_r": (111.0, 30.0),
    "mouth": (96.0, 54.0),
}


def _render_front(
    atlas: PartAtlas,
    *,
    root_offset: tuple[float, float] = (0.0, 0.0),
    body_angle: float = 0.0,
    arm_l_angle: float = 0.0,
    arm_r_angle: float = 0.0,
    leg_l_angle: float = 0.0,
    leg_r_angle: float = 0.0,
    arm_style: str = "relaxed",
    blink: float = 0.0,
    sad: bool = False,
) -> Image.Image:
    body_anchor = (FRONT_ROOT[0] + root_offset[0], FRONT_ROOT[1] + root_offset[1])
    hip_l = _joint(FRONT_JOINTS["hip_l"], FRONT_ROOT, root_offset, body_angle)
    hip_r = _joint(FRONT_JOINTS["hip_r"], FRONT_ROOT, root_offset, body_angle)
    shoulder_l = _joint(FRONT_JOINTS["shoulder_l"], FRONT_ROOT, root_offset, body_angle)
    shoulder_r = _joint(FRONT_JOINTS["shoulder_r"], FRONT_ROOT, root_offset, body_angle)

    layers = [
        _part_layer(atlas.get("leg_front_l"), 53, hip_l, body_angle + leg_l_angle),
        _part_layer(atlas.get("leg_front_r"), 53, hip_r, body_angle + leg_r_angle),
        _part_layer(atlas.get("front_body"), 151, body_anchor, body_angle),
    ]

    if arm_style == "relaxed":
        layers.extend(
            (
                _part_layer(atlas.get("arm_relaxed_l"), 77, shoulder_l, body_angle + arm_l_angle),
                _part_layer(atlas.get("arm_relaxed_r"), 77, shoulder_r, body_angle + arm_r_angle),
            )
        )
    elif arm_style == "thinking":
        layers.extend(
            (
                _part_layer(atlas.get("arm_bent_l"), 74, shoulder_l, body_angle + arm_l_angle),
                _part_layer(atlas.get("arm_bent_r"), 74, shoulder_r, body_angle + arm_r_angle),
            )
        )
    else:
        raise ValueError(f"Unknown front arm style: {arm_style}")

    if blink > 0:
        blink_height = 9 + 7 * blink
        for part_name, point in (("eye_closed_l", FRONT_JOINTS["eye_l"]), ("eye_closed_r", FRONT_JOINTS["eye_r"])):
            anchor = _joint(point, FRONT_ROOT, root_offset, body_angle)
            layers.append(_part_layer(atlas.get(part_name), blink_height, anchor, body_angle))
    if sad:
        mouth_anchor = _joint(FRONT_JOINTS["mouth"], FRONT_ROOT, root_offset, body_angle)
        layers.append(_part_layer(atlas.get("mouth_sad"), 8, mouth_anchor, body_angle))
    return _compose(layers)


def render_idle(atlas: PartAtlas) -> tuple[list[Image.Image], list[dict[str, object]]]:
    turnaround = Image.open(INTEGRATED_IDLE_SOURCE).convert("RGBA")
    base = _fit_full_subject(turnaround.crop((0, 60, 620, 970)))
    offsets = ((0, 0), (0, -1), (0, -2), (0, -2), (0, -1), (0, 0), (0, 1), (0, 0))
    blinks = (0.0, 0.0, 0.45, 1.0, 0.45, 0.0, 0.0, 0.0)
    frames: list[Image.Image] = []
    for index in range(FRAME_COUNT):
        frame = _translate_full_frame(base, offsets[index])
        if blinks[index] > 0:
            height = 9 + 7 * blinks[index]
            eye_layers = [
                _part_layer(atlas.get("eye_closed_l"), height, (81, 30 + offsets[index][1])),
                _part_layer(atlas.get("eye_closed_r"), height, (111, 30 + offsets[index][1])),
            ]
            eye_overlay = _compose(eye_layers)
            frame.alpha_composite(eye_overlay)
        frames.append(frame)
    digest = hashlib.sha256(base.tobytes()).hexdigest()
    debug = [
        {
            "root": offsets[index],
            "blink": blinks[index],
            "source": "single integrated full-body master",
            "base_hash": digest,
        }
        for index in range(FRAME_COUNT)
    ]
    return frames, debug


SIDE_ROOT = (96.0, 158.0)
SIDE_SHOULDER = (82.0, 84.0)
SIDE_HIP_NEAR = (101.0, 148.0)
SIDE_HIP_FAR = (83.0, 148.0)


def _foot_contact(layer: Image.Image) -> tuple[float, float]:
    alpha = layer.getchannel("A")
    bbox = alpha.getbbox()
    if bbox is None:
        raise ValueError("Empty leg layer")
    pixels = alpha.load()
    bottom = bbox[3] - 1
    xs: list[int] = []
    for y in range(max(bbox[1], bottom - 18), bottom + 1):
        for x in range(bbox[0], bbox[2]):
            if pixels[x, y] >= 80:
                xs.append(x)
    if not xs:
        return (bbox[0] + bbox[2]) / (2 * SUPERSAMPLE), bottom / SUPERSAMPLE
    xs.sort()
    return xs[len(xs) // 2] / SUPERSAMPLE, bottom / SUPERSAMPLE


def render_running_right(atlas: PartAtlas) -> tuple[list[Image.Image], list[dict[str, object]]]:
    near_angles = (20, 12, 2, -12, -20, -12, -2, 12)
    far_angles = (-20, -12, -2, 12, 20, 12, 2, -12)
    body_angles = (-1.0, -0.4, 0.0, 0.5, 1.0, 0.5, 0.0, -0.4)
    near_bent = (False, False, False, True, False, False, False, True)
    far_bent = (False, True, True, True, False, True, True, True)
    frames: list[Image.Image] = []
    debug: list[dict[str, object]] = []

    for index in range(FRAME_COUNT):
        stance_is_near = index < 4
        stance_hip = SIDE_HIP_NEAR if stance_is_near else SIDE_HIP_FAR
        stance_angle = near_angles[index] if stance_is_near else far_angles[index]
        stance_name = "leg_side_straight_l" if stance_is_near else "leg_side_straight_r"
        stance_probe = _part_layer(
            atlas.get(stance_name),
            57,
            stance_hip,
            stance_angle,
            flip=True,
        )
        contact_x, contact_y = _foot_contact(stance_probe)
        # Keep the torso centered inside its cell. Horizontal foot locking is
        # handled by the desktop pet's world movement; shifting the whole
        # sprite to pin a foot would make the character visibly jump in place.
        root_offset = (0.0, 201.0 - contact_y)
        body_angle = body_angles[index]

        def shifted(point: tuple[float, float]) -> tuple[float, float]:
            return point[0] + root_offset[0], point[1] + root_offset[1]

        near_name = "leg_side_bent_l" if near_bent[index] else "leg_side_straight_l"
        far_name = "leg_side_bent_r" if far_bent[index] else "leg_side_straight_r"
        near_leg = _part_layer(
            atlas.get(near_name),
            57,
            shifted(SIDE_HIP_NEAR),
            near_angles[index],
            flip=True,
            trim_top=0.07,
            feather_top=0.10,
        )
        far_leg = _part_layer(
            atlas.get(far_name),
            55,
            shifted(SIDE_HIP_FAR),
            far_angles[index],
            flip=True,
            brightness=0.84,
            trim_top=0.07,
            feather_top=0.10,
        )
        far_arm = _part_layer(
            atlas.get("arm_side_r"),
            72,
            shifted((77.0, 84.0)),
            -near_angles[index] * 0.55,
            flip=True,
            brightness=0.86,
            trim_top=0.09,
            feather_top=0.10,
        )
        body = _part_layer(
            atlas.get("side_body"),
            148,
            shifted(SIDE_ROOT),
            body_angle,
            flip=True,
        )
        near_arm = _part_layer(
            atlas.get("arm_side_l"),
            74,
            shifted(SIDE_SHOULDER),
            -far_angles[index] * 0.55,
            flip=True,
            trim_top=0.09,
            feather_top=0.10,
        )
        # Far limbs begin behind the torso. Near limbs use a soft alpha ramp
        # over the uninterrupted body surface, so the joint has no cut edge.
        frames.append(_compose([far_leg, far_arm, body, near_leg, near_arm]))
        debug.append(
            {
                "root": root_offset,
                "body_angle": body_angle,
                "near_leg_angle": near_angles[index],
                "far_leg_angle": far_angles[index],
                "stance": "near" if stance_is_near else "far",
                "stance_contact": (contact_x, 201.0),
            }
        )
    return frames, debug


def load_integrated_running() -> tuple[list[Image.Image], list[dict[str, object]]]:
    frames = [Image.open(RUN_AI_DIR / f"{index:02d}.png").convert("RGBA") for index in range(FRAME_COUNT)]
    for index, frame in enumerate(frames):
        if frame.size != (CELL_WIDTH, CELL_HEIGHT):
            raise ValueError(f"Integrated run frame {index} has size {frame.size}")
    debug = [
        {
            "source": "AI-integrated from fixed skeleton pose guide",
            "source_index": index,
            "seamless_full_character": True,
        }
        for index in range(FRAME_COUNT)
    ]
    return frames, debug


def load_v4_integrated_action(
    action: str,
) -> tuple[list[Image.Image], list[dict[str, object]]]:
    source_dir = V4_ACTION_DIRS[action]
    frames = [
        Image.open(source_dir / f"{index:02d}.png").convert("RGBA")
        for index in range(FRAME_COUNT)
    ]
    for index, frame in enumerate(frames):
        if frame.size != (CELL_WIDTH, CELL_HEIGHT):
            raise ValueError(f"V4 {action} frame {index} has size {frame.size}")

    debug: list[dict[str, object]] = []
    for index, frame in enumerate(frames):
        entry: dict[str, object] = {
            "source": "single 4x2 AI-integrated action sheet from fixed pose sequence",
            "source_index": index,
            "frame_hash": hashlib.sha256(frame.tobytes()).hexdigest(),
            "seamless_full_character": True,
        }
        if action == "walking-right":
            entry.update(
                {
                    "reference_video_frame": (66, 70, 74, 78, 83, 87, 91, 95)[index],
                    "reference_cycle_frames": 33,
                    "three_quarter_depth": True,
                }
            )
        elif action == "failed":
            entry["one_shot_progression"] = True
        elif action == "idle":
            entry["feet_locked_breathing"] = True
        elif action == "waiting":
            entry["connected_arm_head_gaze_motion"] = True
        debug.append(entry)
    return frames, debug


def render_failed(atlas: PartAtlas) -> tuple[list[Image.Image], list[dict[str, object]]]:
    _ = atlas
    base = Image.open(INTEGRATED_FAILED_SOURCE).convert("RGBA")
    offsets = ((0, 0), (0, 1), (0, 2), (0, 3), (0, 4), (0, 4), (0, 4), (0, 4))
    x_tremble = (0, 0, -1, 0, 1, 0, -1, 0)
    frames = [_translate_full_frame(base, (x_tremble[index], offsets[index][1])) for index in range(FRAME_COUNT)]
    digest = hashlib.sha256(base.tobytes()).hexdigest()
    debug = [
        {
            "root": (x_tremble[index], offsets[index][1]),
            "source": "single integrated failed-pose master",
            "base_hash": digest,
        }
        for index in range(FRAME_COUNT)
    ]
    return frames, debug


def render_waiting(atlas: PartAtlas) -> tuple[list[Image.Image], list[dict[str, object]]]:
    _ = atlas
    base = Image.open(WAITING_DIR / "base-without-chin-hand.png").convert("RGBA")
    hand = Image.open(WAITING_DIR / "chin-hand.png").convert("RGBA")
    offsets = ((0, 0), (0, -1), (1, -2), (1, -1), (0, 0), (0, 1), (-1, 0), (0, -1))
    frames: list[Image.Image] = []
    debug: list[dict[str, object]] = []
    base_hash = hashlib.sha256(base.tobytes()).hexdigest()
    hand_hash = hashlib.sha256(hand.tobytes()).hexdigest()
    for offset in offsets:
        frame = base.copy()
        frame.alpha_composite(hand, offset)
        frames.append(frame)
        debug.append(
            {
                "root": (0, 0),
                "base_hash": base_hash,
                "hand_hash": hand_hash,
                "chin_hand_offset": offset,
            }
        )
    return frames, debug


def load_laughter() -> tuple[list[Image.Image], list[dict[str, object]]]:
    frames = [Image.open(LAUGH_DIR / f"{index:02d}.png").convert("RGBA") for index in range(FRAME_COUNT)]
    for index, frame in enumerate(frames):
        if frame.size != (CELL_WIDTH, CELL_HEIGHT):
            raise ValueError(f"Laughter reference frame {index} has size {frame.size}")
    debug = [
        {"source": "single continuous reference video", "source_index": index, "feet_locked": True}
        for index in range(FRAME_COUNT)
    ]
    return frames, debug


def render_suit(mode: str) -> tuple[list[Image.Image], list[dict[str, object]]]:
    base = Image.open(SUIT_DIR / "base-without-hands.png").convert("RGBA")
    left = Image.open(SUIT_DIR / "left-hand.png").convert("RGBA")
    right = Image.open(SUIT_DIR / "right-hand.png").convert("RGBA")
    if mode == "coding":
        left_y = (0, -2, 0, -1, 0, -2, 0, -1)
        right_y = (-2, 0, -1, 0, -2, 0, -1, 0)
        left_x = (0, 0, 1, 0, 0, 0, -1, 0)
        right_x = (0, -1, 0, 0, 0, 1, 0, 0)
    elif mode == "review":
        left_y = (0, 0, -1, 0, 0, -1, 0, 0)
        right_y = (0, -1, 0, 0, -1, 0, -1, 0)
        left_x = (0, 0, 0, 1, 1, 0, 0, 0)
        right_x = (0, 0, -1, -1, 0, 0, 1, 1)
    else:
        raise ValueError(f"Unknown suit mode: {mode}")

    frames: list[Image.Image] = []
    debug: list[dict[str, object]] = []
    for index in range(FRAME_COUNT):
        frame = base.copy()
        frame.alpha_composite(left, (left_x[index], left_y[index]))
        frame.alpha_composite(right, (right_x[index], right_y[index]))
        frames.append(frame)
        debug.append(
            {
                "base_hash": hashlib.sha256(base.tobytes()).hexdigest(),
                "left_hand_offset": (left_x[index], left_y[index]),
                "right_hand_offset": (right_x[index], right_y[index]),
            }
        )
    return frames, debug


def render_all_actions() -> tuple[dict[str, list[Image.Image]], dict[str, object]]:
    atlas = PartAtlas()
    idle, idle_debug = load_v4_integrated_action("idle")
    running_right, run_debug = load_v4_integrated_action("walking-right")
    running_left = [frame.transpose(Image.Transpose.FLIP_LEFT_RIGHT) for frame in running_right]
    laughter, laugh_debug = load_laughter()
    failed, failed_debug = load_v4_integrated_action("failed")
    waiting, waiting_debug = load_v4_integrated_action("waiting")
    coding, coding_debug = render_suit("coding")
    review, review_debug = render_suit("review")

    actions = {
        "idle": idle,
        "running-right": running_right,
        "running-left": running_left,
        "laugh": laughter,
        "failed": failed,
        "waiting": waiting,
        "coding": coding,
        "review": review,
    }
    debug: dict[str, object] = {
        "architecture": "integrated-ai-action-sheets-v4",
        "part_hashes": atlas.hashes(),
        "actions": {
            "idle": idle_debug,
            "running-right": run_debug,
            "running-left": [{**entry, "mirrored_from": "running-right"} for entry in run_debug],
            "laugh": laugh_debug,
            "failed": failed_debug,
            "waiting": waiting_debug,
            "coding": coding_debug,
            "review": review_debug,
        },
    }
    return actions, debug


def build_gaze_frames(idle: Image.Image) -> list[Image.Image]:
    frames: list[Image.Image] = []
    for direction in range(16):
        angle = direction * 22.5
        radians = math.radians(angle)
        dx = round(math.sin(radians) * 2.2)
        dy = round(-math.cos(radians) * 1.8)
        directed = idle.copy()
        draw = ImageDraw.Draw(directed)
        for center_x, center_y, green in (
            (81, 30, (143, 184, 111, 255)),
            (111, 30, (139, 180, 107, 255)),
        ):
            draw.ellipse((center_x - 4, center_y - 4, center_x + 4, center_y + 4), fill=green)
            draw.ellipse(
                (center_x + dx - 3, center_y + dy - 3, center_x + dx + 3, center_y + dy + 3),
                fill=(7, 6, 3, 255),
            )
        frames.append(directed)
    return frames
