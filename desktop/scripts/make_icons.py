"""Genera icone minime per la build Tauri senza dipendenze esterne."""

from pathlib import Path
import struct
import zlib

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / "src-tauri" / "icons"


def write_ico(size: int) -> None:
    rows = []
    for y in range(size - 1, -1, -1):
        row = bytearray()
        for x in range(size):
            border = x < 3 or y < 3 or x > size - 4 or y > size - 4
            row.extend((255, 255, 255, 255) if border else (219, 96, 37, 255))
        rows.append(bytes(row))
    xor = b"".join(rows)
    and_mask = b"\x00" * (size * size // 8)
    info = struct.pack(
        "<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, len(xor), 0, 0, 0, 0
    )
    image = info + xor + and_mask
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(image), 22)
    (ICONS / "icon.ico").write_bytes(header + entry + image)


def png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def write_png(size: int) -> None:
    raw = b"".join(b"\x00" + bytes((37, 96, 219, 255)) * size for _ in range(size))
    png = b"\x89PNG\r\n\x1a\n"
    png += png_chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
    png += png_chunk(b"IDAT", zlib.compress(raw, 9))
    png += png_chunk(b"IEND", b"")
    (ICONS / "icon.png").write_bytes(png)


def main() -> None:
    ICONS.mkdir(parents=True, exist_ok=True)
    write_ico(32)
    write_png(128)
    print("Icone create.")


if __name__ == "__main__":
    main()
