import io
import struct
from pathlib import Path

import resvg_py
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets/icon/azerlingo.svg"
ICO_PATH = ROOT / "assets/icon/azerlingo.ico"
ADDON_TEXTURE_PATH = ROOT / "addon/AzerLingo/AzerLingo.tga"
ICO_SIZES = (16, 24, 32, 48, 256)
ADDON_TEXTURE_SIZE = 64


def render(size: int) -> Image.Image:
    png = resvg_py.svg_to_bytes(
        svg_path=str(SOURCE), width=size, height=size, skip_system_fonts=True
    )
    return Image.open(io.BytesIO(bytes(png))).convert("RGBA")


def ico_entry_bytes(size: int) -> bytes:
    image = render(size)
    flipped = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    pixels = flipped.tobytes("raw", "BGRA")
    transparent = flipped.getchannel("A").point(lambda alpha: 255 if alpha == 0 else 0)
    mask_row_bytes = (size + 31) // 32 * 4
    packed_row_bytes = (size + 7) // 8
    packed = transparent.convert("1").tobytes()
    mask = b"".join(
        packed[row * packed_row_bytes :][:packed_row_bytes].ljust(mask_row_bytes, b"\0")
        for row in range(size)
    )
    header = struct.pack("<IiiHHIIiiII", 40, size, 2 * size, 1, 32, 0, 0, 0, 0, 0, 0)
    return header + pixels + mask


def ico_bytes() -> bytes:
    entries = [(size, ico_entry_bytes(size)) for size in ICO_SIZES]
    directory = struct.pack("<HHH", 0, 1, len(entries))
    offset = len(directory) + 16 * len(entries)
    for size, entry in entries:
        directory += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(entry), offset)
        offset += len(entry)
    return directory + b"".join(entry for _, entry in entries)


def addon_texture_bytes() -> bytes:
    buffer = io.BytesIO()
    render(ADDON_TEXTURE_SIZE).save(buffer, format="TGA")
    return buffer.getvalue()


def main() -> None:
    ICO_PATH.write_bytes(ico_bytes())
    ADDON_TEXTURE_PATH.write_bytes(addon_texture_bytes())


if __name__ == "__main__":
    main()
