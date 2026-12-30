"""Synthetic pictures for artwork tests, generated on demand. Nothing is stored in Git.

A picture is a pointy-top hexagon on a canvas of its bounding box, grey inside and
transparent outside, with a square of its own colour towards the middle of each edge.
"""

from __future__ import annotations

import json
import math
import struct
import zlib
from pathlib import Path

WIDTH, HEIGHT = 173, 200  # √3 : 2
GREY = (128, 128, 128, 255)
# Edge 0 is east, then counterclockwise, as the board numbers them.
EDGE_COLOURS = ((255, 0, 0), (255, 255, 0), (0, 255, 0), (0, 255, 255), (0, 0, 255), (255, 0, 255))


def png(width: int, height: int, pixel) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    rows = b"".join(b"\0" + bytes(v for x in range(width) for v in pixel(x, y)) for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def marked_hexagon(marked: bool = True) -> bytes:
    cx, cy, radius = WIDTH / 2, HEIGHT / 2, HEIGHT / 2
    inner = radius * math.sqrt(3) / 2

    def pixel(x: int, y: int):
        dx, dy = x + 0.5 - cx, y + 0.5 - cy
        if abs(dx) > inner + 0.5 or abs(dy) > radius - abs(dx) / math.sqrt(3) + 0.5:
            return (0, 0, 0, 0)
        for edge, colour in enumerate(EDGE_COLOURS if marked else ()):
            angle = -math.radians(60 * edge)
            if math.hypot(dx - 0.62 * radius * math.cos(angle), dy - 0.62 * radius * math.sin(angle)) < 13:
                return (*colour, 255)
        return GREY

    return png(WIDTH, HEIGHT, pixel)


def artwork_folder(folder: Path, entries=(("test_marked", "HEX_4A"), ("test_plain", "HEX_6A"))) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    listed = []
    for artwork_id, tile_id in entries:
        (folder / f"{artwork_id}.png").write_bytes(marked_hexagon(marked="marked" in artwork_id))
        listed.append({"artwork_id": artwork_id, "tile_id": tile_id, "file": f"{artwork_id}.png"})
    (folder / "manifest.json").write_text(json.dumps({"version": 1, "artworks": listed}), encoding="utf-8")
    return folder
