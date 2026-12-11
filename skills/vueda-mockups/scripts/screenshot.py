#!/usr/bin/env python3
"""Save a PNG of a mockup page with headless Chromium or Chrome.

    python3 screenshot.py PAGE.html OUT.png [--width 1280] [--height 3000] [--no-trim]

The page renders at the given window width. The window height must be at
least the page's height, or the image is cut off. With Pillow installed, the
script trims the blank space below the content and to its sides. Without
Pillow, it keeps the full window and says so.

The script looks for chromium, chromium-browser, google-chrome, and
google-chrome-stable on PATH. Set CHROME to use another browser binary.

The script runs the browser binary directly, so the skill needs only the
Python standard library in the projects that install it. Playwright would add
a package and a separate browser download to each of those projects. In
exchange, the caller sets the window height, and a fixed time budget stands in
for waiting on web fonts.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


BROWSERS = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable")
TRIM_MARGIN = 24


def find_browser() -> str:
    """Return the browser binary from CHROME or the first known name on PATH."""
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    for name in BROWSERS:
        path = shutil.which(name)
        if path:
            return path
    raise SystemExit(f"No browser found. Install one of {', '.join(BROWSERS)}, or set CHROME.")


def capture(page: Path, out: Path, width: int, height: int) -> None:
    """Write a window-sized PNG of page to out."""
    command = [
        find_browser(),
        "--headless=new",
        "--no-sandbox",
        "--disable-gpu",
        "--hide-scrollbars",
        f"--window-size={width},{height}",
        # Gives web fonts time to load before the capture.
        "--virtual-time-budget=8000",
        f"--screenshot={out}",
        page.resolve().as_uri(),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode != 0 or not out.exists():
        raise SystemExit(f"The browser did not write {out}:\n{result.stderr}")


def trim(path: Path) -> bool:
    """Crop blank space around the content. Returns False when Pillow is missing."""
    try:
        from PIL import Image
        from PIL import ImageChops
    except ImportError:
        return False
    image = Image.open(path).convert("RGB")
    background = Image.new("RGB", image.size, image.getpixel((image.width - 1, image.height - 1)))
    box = ImageChops.difference(image, background).getbbox()
    if box:
        left, _, right, bottom = box
        image.crop(
            (
                max(0, left - TRIM_MARGIN),
                0,
                min(image.width, right + TRIM_MARGIN),
                min(image.height, bottom + TRIM_MARGIN),
            )
        ).save(path)
    return True


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("page", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=3000)
    parser.add_argument("--no-trim", action="store_true")
    args = parser.parse_args(argv)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        raw = Path(work) / "page.png"
        capture(args.page, raw, args.width, args.height)
        if not args.no_trim and not trim(raw):
            print("Pillow is not installed, so the image keeps the full window height.", file=sys.stderr)
        shutil.copyfile(raw, args.out)
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
