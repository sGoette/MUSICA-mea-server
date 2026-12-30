#!/usr/bin/env python3
"""Render every icon and artwork file from the SVG master in ui/public/icons/
(run `make ui` afterwards: the build copies them into src/musicamea/frontend/icons/).

Mac only: uses macOS's `sips` to rasterize the SVG. The server just serves the results.
Re-run after changing the master: python3 tools/make_icons.py
"""

import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ICONS = Path(__file__).resolve().parents[1] / "ui" / "public" / "icons"
MASTER = ICONS / "musicamea.svg"  # the MUSICA mea app's icon

# (output file in icons/, size in px, transparent). Transparent (no background square, and
# cropped to the lettering) where the place it is shown has its own background: browser tabs
# and the Pro-Ject app's list. Opaque where transparency goes wrong: iOS fills a transparent
# Home Screen icon with black, Android puts manifest icons on its own shapes.
PNGS = [
    ("favicon-32.png", 32, True),
    ("apple-touch-icon.png", 180, False),  # iOS rounds the corners itself
    ("icon-192.png", 192, False),  # web manifest
    ("icon-512.png", 512, False),
    ("renderer-48.png", 48, True),  # UPnP <iconList> (renderer.py)
    ("renderer-120.png", 120, True),
    ("renderer-256.png", 256, True),
]
# The master's full-size background square and canvas, replaced in the transparent files.
BACKGROUND = re.compile(r'<rect width="1024" height="1024" fill="[^"]*"/>')
CANVAS, CROPPED = 'viewBox="0 0 1024 1024"', 'viewBox="66 104 892 892"'
# "Now playing" artwork that OwnTone sends to AirPlay devices. 600 px, OwnTone's AirPlay
# limit: bigger artwork it re-encodes at low quality; this size goes out as it is
# (records.AIRPLAY_PX, RESULTS.md 2026-11-28).
ARTWORK = ("now-playing.jpg", 600, 92)
# Browsers ask for /favicon.ico; at 16 px only the cropped lettering is recognisable.
FAVICON_ICO = (ICONS.parent / "favicon.ico", (16, 32, 48))


def sips(src: Path, out: Path, size: int, fmt: str = "png", quality: int = 0) -> None:
    cmd = ["sips", "-s", "format", fmt]
    if quality:
        cmd += ["-s", "formatOptions", str(quality)]
    cmd += ["-z", str(size), str(size), str(src), "--out", str(out)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)


def lettering_only(master: Path, tmp: Path) -> Path:
    """A copy of the master without its background square, cropped to the lettering."""
    text, count = BACKGROUND.subn("", master.read_text())
    if count != 1 or text.count(CANVAS) != 1:
        raise SystemExit(f"{master.name}: expected a {CANVAS} and one background <rect> of "
                         "that size")
    out = tmp / f"{master.stem}-transparent.svg"
    out.write_text(text.replace(CANVAS, CROPPED))
    return out


def ico(pngs: list) -> bytes:
    """An .ico holding PNG images (allowed since Windows Vista, read by all browsers)."""
    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, data = b"", b""
    for size, png in pngs:
        dim = 0 if size >= 256 else size  # 0 means 256
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    return header + entries + data


def main() -> int:
    if sys.platform != "darwin":
        print("make_icons.py needs macOS (sips)", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        for name, size, transparent in PNGS:
            sips(lettering_only(MASTER, Path(tmp)) if transparent else MASTER,
                 ICONS / name, size)
            print(f"icons/{name}  {size}x{size}{'  transparent' if transparent else ''}")
    name, size, quality = ARTWORK
    sips(MASTER, ICONS / name, size, "jpeg", quality)
    print(f"icons/{name}  {size}x{size} JPEG")
    out, sizes = FAVICON_ICO
    with tempfile.TemporaryDirectory() as tmp:
        pngs, src = [], lettering_only(MASTER, Path(tmp))
        for size in sizes:
            png = Path(tmp) / f"{size}.png"
            sips(src, png, size)
            pngs.append((size, png.read_bytes()))
    out.write_bytes(ico(pngs))
    print(f"{out.name}  {', '.join(map(str, sizes))} px")
    return 0


if __name__ == "__main__":
    sys.exit(main())
