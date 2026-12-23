#!/usr/bin/env python3
"""Create the 256px PNG icon required by AppImage's desktop integration."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path


SIZE = 256
NAVY = (39, 57, 95, 255)
PAPER = (247, 248, 251, 255)
BLUE = (85, 120, 216, 255)


def rounded_rect(x: int, y: int, left: int, top: int, right: int, bottom: int, radius: int) -> bool:
    if not (left <= x < right and top <= y < bottom):
        return False
    cx = min(max(x, left + radius), right - radius - 1)
    cy = min(max(y, top + radius), bottom - radius - 1)
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius**2


def png_chunk(kind: bytes, data: bytes) -> bytes:
    payload = kind + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)


def main() -> None:
    rows = bytearray()
    for y in range(SIZE):
        rows.append(0)  # PNG filter: None
        for x in range(SIZE):
            if rounded_rect(x, y, 16, 20, 240, 224, 42):
                color = NAVY
            elif rounded_rect(x, y, 42, 67, 214, 182, 16) or (84 <= x <= 127 and 176 <= y <= 210 and y <= 210 - (x - 84) * 0.65):
                color = PAPER
            elif any((x - cx) ** 2 + (y - 124) ** 2 <= 11**2 for cx in (84, 128, 172)):
                color = BLUE
            else:
                color = (0, 0, 0, 0)
            rows.extend(color)

    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    image = b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", header)
    image += png_chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + png_chunk(b"IEND", b"")
    Path(__file__).with_name("codex-chat-manager.png").write_bytes(image)


if __name__ == "__main__":
    main()
