from datetime import datetime
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from uuid import uuid4


SIZE = (1920, 1080)
FPS = 30
FPS_OPTIONS = (30, 60)


def end_frame(fps, duration_seconds):
    return round(duration_seconds * fps) - 1


def loader(name, path, x, last_frame):
    filename = json.dumps(path.as_posix(), ensure_ascii=False)
    png = path.suffix == ".png"
    format_id = "PNGFormat" if png else "OpenEXRFormat"
    inputs = '["Clip1.PNGFormat.PostMultiply"] = Input { Value = 1 }' if png else ""
    return f'''{name} = Loader {{
        NameSet = true,
        Clips = {{ Clip {{ ID = "Clip1", Filename = {filename}, FormatID = "{format_id}",
            StartFrame = -1, LengthSetManually = true, TrimIn = 0, TrimOut = 0,
            ExtendFirst = 0, ExtendLast = {last_frame}, Loop = 0, AspectMode = 0,
            Depth = 0, TimeCode = 0, GlobalStart = 0, GlobalEnd = {last_frame} }} }},
        Inputs = {{ {inputs} }}, ViewInfo = OperatorInfo {{ Pos = {{ {x}, 0 }} }}
    }}'''


def fusion_composition(tools, fps, last_frame):
    tools_text = ",\n    ".join(tools)
    return f'''Composition {{
    CurrentTime = 0, RenderRange = {{ 0, {last_frame} }}, GlobalRange = {{ 0, {last_frame} }},
    HiQ = true, Tools = {{
    {tools_text}
    }},
    Prefs = {{ Comp = {{ FrameFormat = {{ Width = {SIZE[0]}, Height = {SIZE[1]}, Rate = {fps} }},
        Unsorted = {{ GlobalStart = 0, GlobalEnd = {last_frame} }} }} }}
}}
'''


def write_exr(image, path):
    """Write a single scanline OpenEXR with half-float, premultiplied ABGR."""
    import numpy as np

    def attribute(name, type_name, data):
        return name + b"\0" + type_name + b"\0" + struct.pack("<I", len(data)) + data

    width, height = image.size
    window = struct.pack("<iiii", 0, 0, width - 1, height - 1)
    channels = b"".join(bytes([channel, 0]) + struct.pack("<iB3xii", 1, 0, 1, 1) for channel in b"ABGR")
    header = struct.pack("<II", 20000630, 2) + b"".join((
        attribute(b"channels", b"chlist", channels + b"\0"),
        attribute(b"compression", b"compression", b"\0"),
        attribute(b"dataWindow", b"box2i", window),
        attribute(b"displayWindow", b"box2i", window),
        attribute(b"lineOrder", b"lineOrder", b"\0"),
        attribute(b"pixelAspectRatio", b"float", struct.pack("<f", 1)),
        attribute(b"screenWindowCenter", b"v2f", struct.pack("<ff", 0, 0)),
        attribute(b"screenWindowWidth", b"float", struct.pack("<f", 1)),
    )) + b"\0"
    packed_row_size = width * 4 * 2
    first_row = len(header) + height * 8
    pixels = np.asarray(image.convert("RGBA"), dtype=np.float32) / 255
    pixels[:, :, :3] *= pixels[:, :, 3:4]
    planes = pixels[:, :, ::-1].transpose(0, 2, 1).astype("<f2")
    with path.open("wb") as stream:
        stream.write(header)
        stream.write(struct.pack(f"<{height}Q", *(
            first_row + row * (8 + packed_row_size) for row in range(height)
        )))
        for row, samples in enumerate(planes):
            stream.write(struct.pack("<iI", row, packed_row_size))
            stream.write(samples.tobytes())


def export_composition(layers, parent, build_graph, *, exr=False, fps=FPS):
    parent = Path(parent).resolve(strict=True)
    label = f"Collage-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:6]}"
    destination = parent / label
    suffix = ".exr" if exr else ".png"
    files = {name: destination / "media" / f"{name}{suffix}" for name in layers}
    graph = build_graph(files, fps)
    with TemporaryDirectory(dir=parent, prefix=".collage-") as stage:
        stage = Path(stage)
        media = stage / "media"
        media.mkdir()
        for name, file in files.items():
            if exr:
                write_exr(layers[name], media / file.name)
            else:
                layers[name].save(media / file.name, compress_level=3)
        (stage / "collage.comp").write_text(graph, encoding="utf-8")
        stage.rename(destination)
    return destination / "collage.comp"
