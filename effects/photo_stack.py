from dataclasses import dataclass, replace
from functools import lru_cache
from math import pi, sin, tau

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from collage_export import FPS, FPS_OPTIONS, SIZE, end_frame, fusion_composition, loader
from localization import Text

from .spec import Effect, Source, Toggle, UnsupportedImage


DURATION_SECONDS = 4
SOURCES = (
    Source("paper", Text("Бумага", "Paper"), "paper.png"),
    Source("left", Text("Слева", "Left photo"), "left.png"),
    Source("right", Text("Справа", "Right photo"), "right.png"),
    Source("character", Text("Персонаж или предмет", "Character or object"), "character.png"),
)
TOGGLES = (
    Toggle("live_background", Text("Живой фон", "Animated background"), "paper"),
    Toggle("keep_background", Text("Сохранить фон персонажа", "Keep character background"),
           "character", reprepare=True),
)
MESSAGES = {
    "cutout_unavailable": Text("Автовырезка недоступна. Персонаж оформлен на бумажной карточке.",
                              "Automatic cutout is unavailable. The character is shown on a paper card."),
    "cutout_failed": Text("Фон не отделился. Использована бумажная карточка.",
                         "The background could not be removed. A paper card was used."),
    "cutout_empty": Text("Силуэт пуст. Выбери другое изображение или сохрани его фон.",
                        "The silhouette is empty. Choose another image or keep its background."),
}
PAPER_ALTERNATES = ("paper-b", "paper-c")
PAPER_CYCLE = ("paper", PAPER_ALTERNATES[0], "paper", PAPER_ALTERNATES[1])
PAPER_CHANGES_PER_SECOND = 5
PAPER = "#f5ebd8"
CARD = (622, 468)


@dataclass(frozen=True)
class Pose:
    frame: int | float
    x: float
    y: float
    angle: float


# Motion is authored at 30 fps. Coordinates use Fusion's lower-left origin.
LEFT_START = (-0.22, 0.61, 12)
RIGHT_START = (1.22, 0.59, -11)
CHARACTER_START = (0.535, -0.29, -10)
MOTION = {
    "left": tuple(Pose(*key) for key in (
        (0, *LEFT_START), (5, *LEFT_START), (18, 0.407, 0.596, -10),
        (22, 0.395, 0.589, -6), (25, 0.377, 0.591, -8), (29, 0.383, 0.591, -7),
    )),
    "right": tuple(Pose(*key) for key in (
        (0, *RIGHT_START), (10, *RIGHT_START), (22, 0.603, 0.553, 8),
        (26, 0.636, 0.557, 3), (29, 0.627, 0.557, 5),
    )),
    "character": tuple(Pose(*key) for key in (
        (0, *CHARACTER_START), (30, *CHARACTER_START), (42, 0.552, 0.296, 7),
        (46, 0.544, 0.226, -4), (49, 0.547, 0.248, -2),
    )),
}


def load_image(path):
    with Image.open(path) as source:
        if source.format not in {"JPEG", "PNG"}:
            raise UnsupportedImage()
        return ImageOps.exif_transpose(source).convert("RGBA")


def paper_layer(image):
    paper = Image.new("RGBA", SIZE, PAPER)
    paper.alpha_composite(ImageOps.fit(image, SIZE, Image.Resampling.LANCZOS))
    return paper


def paper_alternates(paper):
    width, height = paper.size
    columns, rows = 12, 8
    xs = [column * width // columns for column in range(columns + 1)]
    ys = [row * height // rows for row in range(rows + 1)]
    alternates = {}

    for name, phase in zip(PAPER_ALTERNATES, (0.55, 3.7)):
        points = {}
        for row, y in enumerate(ys):
            for column, x in enumerate(xs):
                u, v = x / width, y / height
                # Taper the distortion to zero on all four edges.
                weight = sin(pi * u) * sin(pi * v)
                dx = width * 0.013 * weight * sin(tau * (1.45 * v + 0.55 * u) + phase)
                dy = height * 0.018 * weight * sin(tau * (1.45 * u - 0.55 * v) - phase)
                points[column, row] = (x + dx, y + dy)

        mesh = []
        for row in range(rows):
            for column in range(columns):
                box = (xs[column], ys[row], xs[column + 1], ys[row + 1])
                quad = (
                    *points[column, row], *points[column, row + 1],
                    *points[column + 1, row + 1], *points[column + 1, row],
                )
                mesh.append((box, quad))
        alternates[name] = paper.transform(paper.size, Image.Transform.MESH, mesh, Image.Resampling.BICUBIC)
    return alternates


def paper_at(frame, fps):
    step = fps // PAPER_CHANGES_PER_SECOND
    return PAPER_CYCLE[int(frame // step) % len(PAPER_CYCLE)]


def with_shadow(image, mask, position, offset, blur, opacity):
    canvas = Image.new("RGBA", SIZE)
    shadow_mask = Image.new("L", SIZE)
    shadow_mask.paste(mask, (position[0] + offset[0], position[1] + offset[1]))
    shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(blur))
    shadow = Image.new("RGBA", SIZE, "#322419")
    shadow.putalpha(shadow_mask.point(lambda value: round(value * opacity)))
    canvas.alpha_composite(shadow)
    canvas.alpha_composite(image, position)
    return canvas


def paper_card(image, side, size=CARD):
    width, height = size
    if side == "left":
        vertices = ((1, 7), (0.29, 4), (0.58, 1), (0.77, 5), (-5, 3),
                    (-2, 0.38), (-7, 0.71), (-3, -8), (0.61, -2),
                    (0.34, -5), (4, -2), (1, 0.62), (5, 0.32))
    else:
        vertices = ((5, 0), (0.34, 4), (0.66, 1), (-4, 6), (-1, 0.39),
                    (-6, 0.69), (-3, -3), (0.72, -8), (0.38, -3),
                    (2, -6), (6, 0.55), (0, 0.24))

    def coordinate(value, dimension):
        if isinstance(value, float):
            return round(value * dimension)
        return value if value >= 0 else dimension + value

    mask = Image.new("L", size)
    ImageDraw.Draw(mask).polygon(
        [(coordinate(x, width), coordinate(y, height)) for x, y in vertices], fill=255,
    )
    mask = mask.filter(ImageFilter.GaussianBlur(0.6))
    card = Image.new("RGBA", size, "#fbf1dd" if side == "left" else "#eee0c5")
    photo_area = (width - 39, height - 52)
    image_ratio = image.width / image.height
    area_ratio = photo_area[0] / photo_area[1]
    retained = min(image_ratio / area_ratio, area_ratio / image_ratio)
    scale = ImageOps.fit if retained >= 0.8 else ImageOps.contain
    photo = scale(image, photo_area, Image.Resampling.LANCZOS)
    card.alpha_composite(photo, ((width - photo.width) // 2, 17 + (photo_area[1] - photo.height) // 2))
    card.putalpha(mask)
    position = ((SIZE[0] - width) // 2, (SIZE[1] - height) // 2)
    return with_shadow(card, mask, position, (5, 10), 10, 0.37)


@lru_cache(maxsize=1)
def segmentation_session():
    from rembg import new_session

    return new_session("isnet-general-use", providers=["CPUExecutionProvider"])


def cutout_layer(image, keep_background=False):
    if keep_background:
        return paper_card(image, "right", (380, 334)), None

    original = image
    alpha = image.getchannel("A")
    if alpha.getextrema() == (255, 255):
        # Load inference and its model only for opaque inputs. Background removal runs locally.
        try:
            from rembg import remove

            source = ImageOps.contain(image, (1400, 1400), Image.Resampling.LANCZOS)
            image = remove(source, session=segmentation_session()).convert("RGBA")
        except Exception:
            return paper_card(image, "right", (380, 334)), "cutout_unavailable"
        if image.getchannel("A").getextrema() == (255, 255):
            return paper_card(source, "right", (380, 334)), "cutout_failed"

    box = image.getchannel("A").point(lambda value: 255 if value > 24 else 0).getbbox()
    if box is None:
        return paper_card(original, "right", (380, 334)), "cutout_empty"
    subject = ImageOps.contain(image.crop(box), (486, 455), Image.Resampling.LANCZOS)
    padded = ImageOps.expand(subject, 14)
    outline = padded.getchannel("A").point(lambda value: 255 if value > 100 else 0)
    outline = outline.filter(ImageFilter.MaxFilter(17)).filter(ImageFilter.GaussianBlur(0.65))
    sticker = Image.new("RGBA", padded.size, "#fff4dd")
    sticker.putalpha(outline)
    sticker.alpha_composite(padded)
    position = ((SIZE[0] - sticker.width) // 2, (SIZE[1] - sticker.height) // 2)
    return with_shadow(sticker, sticker.getchannel("A"), position, (6, 12), 11, 0.36), None


def prepare_source(name, path, options):
    image = load_image(path)
    if name == "paper":
        paper = paper_layer(image)
        return {name: paper, **paper_alternates(paper)}, None
    if name == "character":
        cutout, warning = cutout_layer(image, options["keep_background"])
        return {name: cutout}, warning
    return {name: paper_card(image, name)}, None


def pose_at(keys, frame):
    for start, end in zip(keys, keys[1:]):
        if frame <= end.frame:
            amount = max(0, (frame - start.frame) / (end.frame - start.frame))
            eased = amount * amount * (3 - 2 * amount)
            return Pose(frame, *(
                getattr(start, field) + eased * (getattr(end, field) - getattr(start, field))
                for field in ("x", "y", "angle")
            ))
    return keys[-1]


def preview_at(layers, frame, fps, options):
    paper = layers[paper_at(frame, fps) if options["live_background"] else "paper"].copy()
    for name, keys in MOTION.items():
        layer = layers[name]
        pose = pose_at(keys, frame * FPS / fps)
        image = layer.rotate(pose.angle, Image.Resampling.BICUBIC)
        paper.alpha_composite(image, (
            round((pose.x - 0.5) * paper.width), round((0.5 - pose.y) * paper.height),
        ))
    return paper


def spline(name, keys, field):
    # Horizontal handles at thirds produce the same smoothstep as preview_at.
    frames = []
    for index, key in enumerate(keys):
        value = getattr(key, field)
        parts = [f"{value:g}"]
        if index > 0:
            previous = keys[index - 1]
            parts.append(f"LH = {{ {key.frame - (key.frame - previous.frame) / 3:g}, {value:g} }}")
        if index + 1 < len(keys):
            following = keys[index + 1]
            parts.append(f"RH = {{ {key.frame + (following.frame - key.frame) / 3:g}, {value:g} }}")
        frames.append(f"[{key.frame}] = {{ {', '.join(parts)} }}")
    return f"{name} = BezierSpline {{ NameSet = true, KeyFrames = {{ {', '.join(frames)} }} }}"


def paper_switch(name, background, foreground, selected, fps, x):
    spline_name = f"{name}Mix"
    keys = ["[0] = { 0 }"]
    previous = 0
    step = fps // PAPER_CHANGES_PER_SECOND
    for frame in range(step, end_frame(fps, DURATION_SECONDS) + 1, step):
        value = int(paper_at(frame, fps) == selected)
        if value != previous:
            keys.append(f"[{frame}] = {{ {value}, LH = {{ {frame}, {previous} }}, Flags = {{ StepIn = true }} }}")
            previous = value
    return [
        f'''{name} = Dissolve {{ NameSet = true, Transitions = {{ [0] = "DFTDissolve" }}, Inputs = {{
            Background = Input {{ SourceOp = "{background}", Source = "Output" }},
            Foreground = Input {{ SourceOp = "{foreground}", Source = "Output" }},
            Mix = Input {{ SourceOp = "{spline_name}", Source = "Value" }}
        }}, ViewInfo = OperatorInfo {{ Pos = {{ {x}, 44 }} }} }}''',
        f"{spline_name} = BezierSpline {{ NameSet = true, KeyFrames = {{ {', '.join(keys)} }} }}",
    ]


def composition(files, fps):
    if fps not in FPS_OPTIONS:
        raise ValueError(f"Unsupported frame rate: {fps}")
    last_frame = end_frame(fps, DURATION_SECONDS)
    frame_scale = fps // FPS
    tools = [loader("Paper", files["paper"], 0, last_frame)]
    background = "Paper"
    if PAPER_ALTERNATES[0] in files:
        state_b, state_c = PAPER_ALTERNATES
        tools.extend([
            loader("PaperB", files[state_b], -230, last_frame),
            loader("PaperC", files[state_c], -115, last_frame),
            *paper_switch("PaperAB", "Paper", "PaperB", state_b, fps, -115),
            *paper_switch("PaperLive", "PaperAB", "PaperC", state_c, fps, 0),
        ])
        background = "PaperLive"
    for column, (layer, poses) in enumerate(MOTION.items(), 1):
        name = layer.title()
        x = column * 115
        keys = tuple(replace(pose, frame=pose.frame * frame_scale) for pose in poses)
        tools.extend([
            loader(f"{name}Image", files[layer], x, last_frame),
            f'''{name}Transform = Transform {{ NameSet = true, Inputs = {{
                Center = Input {{ SourceOp = "{name}Position", Source = "Value" }},
                Angle = Input {{ SourceOp = "{name}Angle", Source = "Value" }},
                Input = Input {{ SourceOp = "{name}Image", Source = "Output" }}
            }}, ViewInfo = OperatorInfo {{ Pos = {{ {x}, 44 }} }} }}''',
            f'''{name}Position = XYPath {{ DrawMode = "ModifyOnly", Inputs = {{
                X = Input {{ SourceOp = "{name}X", Source = "Value" }},
                Y = Input {{ SourceOp = "{name}Y", Source = "Value" }}
            }} }}''',
            spline(f"{name}X", keys, "x"),
            spline(f"{name}Y", keys, "y"),
            spline(f"{name}Angle", keys, "angle"),
            f'''{name}Merge = Merge {{ NameSet = true, Inputs = {{
                Background = Input {{ SourceOp = "{background}", Source = "Output" }},
                Foreground = Input {{ SourceOp = "{name}Transform", Source = "Output" }}
            }}, ViewInfo = OperatorInfo {{ Pos = {{ {x}, 87 }} }} }}''',
        ])
        background = f"{name}Merge"

    tools.append(f'''MediaOut1 = MediaOut {{ Inputs = {{
        Index = Input {{ Value = "0" }}, Input = Input {{ SourceOp = "{background}", Source = "Output" }}
    }}, ViewInfo = OperatorInfo {{ Pos = {{ 460, 87 }} }} }}''')
    return fusion_composition(tools, fps, last_frame)



def export_layers(layers, options):
    names = tuple(source.id for source in SOURCES)
    if options["live_background"]:
        names += PAPER_ALTERNATES
    return {name: layers[name] for name in names}


PHOTO_STACK = Effect(
    id="photo_stack",
    title=Text("Фото внахлёст", "Photo Stack"),
    duration_seconds=DURATION_SECONDS,
    sources=SOURCES,
    toggles=TOGGLES,
    messages=MESSAGES,
    prepare_source=prepare_source,
    preview_at=preview_at,
    export_layers=export_layers,
    composition=composition,
)
