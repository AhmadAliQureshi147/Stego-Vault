"""Hide and Reveal for a picture file.

crypto.py seals the message. stego.py writes the sealed bytes into the picture.
This file only opens the picture, checks it is large enough, and saves a new file.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from stegovault.crypto import FAILURE_MESSAGE, HEADER_LEN, TAG_LEN, open_package, seal
from stegovault.errors import HideError, RevealError
from stegovault.stego import capacity_bits, embed, max_channel_change, read_bytes, split_alpha

# Re-exported so the window and the tests can import them from one place.
__all__ = [
    "FAILURE_MESSAGE",
    "HEADER_LEN",
    "TAG_LEN",
    "HideError",
    "HideReport",
    "RevealError",
    "capacity_bits",
    "hide",
    "make_sample_picture",
    "max_channel_change",
    "reveal",
]

LOSSLESS_FORMATS = {"png": "PNG", "webp": "WEBP"}
LOSSY_FORMATS = {"jpg": "JPEG", "jpeg": "JPEG"}
FORMATS = {**LOSSLESS_FORMATS, **LOSSY_FORMATS}


@dataclass(frozen=True)
class HideReport:
    output_path: Path
    bits_used: int
    bits_available: int
    image_format: str
    lossy: bool
    max_channel_change: int
    width: int
    height: int


def normalize_format(image_format: str) -> str:
    key = image_format.strip().lower().lstrip(".")
    if key not in FORMATS:
        raise HideError("Choose a picture format: PNG, WEBP, or JPG.")
    return key


def hide(cover_path: str | Path, output_path: str | Path, message: str, password: str, image_format: str = "png") -> HideReport:
    if password == "":
        raise HideError("A password is required.")
    if message == "":
        raise HideError("A message is required.")
    image_format = normalize_format(image_format)
    cover = Path(cover_path).resolve()
    output = Path(output_path).resolve()
    if not cover.is_file():
        raise HideError("Choose a picture first.")
    if cover == output:
        raise HideError("Choose a new file name. The original picture is left unchanged.")

    rgb, alpha = _open_rgb(cover)
    bits_available = capacity_bits(*rgb.size)
    needed_bytes = HEADER_LEN + len(message.encode("utf-8")) + TAG_LEN
    if needed_bytes * 8 > bits_available:
        raise HideError(
            "The picture is too small for this message. Choose a larger picture or a shorter message."
        )

    payload = seal(message, password)
    before = rgb.copy()
    embed(rgb, payload)
    output.parent.mkdir(parents=True, exist_ok=True)
    _save_image(rgb, alpha, output, image_format)
    return HideReport(
        output_path=output,
        bits_used=len(payload) * 8,
        bits_available=bits_available,
        image_format=image_format,
        lossy=image_format in LOSSY_FORMATS,
        max_channel_change=max_channel_change(before, rgb),
        width=rgb.width,
        height=rgb.height,
    )


def reveal(image_path: str | Path, password: str) -> str:
    if password == "":
        raise HideError("A password is required.")
    path = Path(image_path)
    if not path.is_file():
        raise HideError("Choose a picture first.")
    rgb, _alpha = _open_rgb(path)
    header = read_bytes(rgb, HEADER_LEN)
    length = int.from_bytes(header[33:37], "big")
    rest = read_bytes(rgb, length + TAG_LEN, HEADER_LEN * 8)
    return open_package(header + rest, password)


def make_sample_picture(path: str | Path, width: int = 960, height: int = 640) -> Path:
    """Create a picture so the window can be tried without an outside file."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    for y in range(height):
        for x in range(width):
            pixels[x, y] = (
                (28 + (x * 40) // width + (y % 17)) % 256,
                (72 + (y * 90) // height + (x % 13)) % 256,
                (110 + ((x * y) // (width + 20)) + (x % 11)) % 256,
            )
    image.save(destination, format="PNG")
    return destination


def _open_rgb(path: Path) -> tuple[Image.Image, Image.Image | None]:
    try:
        with Image.open(path) as source:
            source.load()
            return split_alpha(source)
    except (HideError, RevealError):
        raise
    except Exception as exc:
        raise HideError("That file could not be opened as a picture.") from exc


def _save_image(image: Image.Image, alpha: Image.Image | None, output: Path, image_format: str) -> None:
    pillow_format = FORMATS[image_format]
    temporary = output.with_suffix(output.suffix + ".writing")
    try:
        if pillow_format == "JPEG":
            image.convert("RGB").save(temporary, format="JPEG", quality=95, subsampling=0)
        elif alpha is not None:
            red, green, blue = image.split()
            merged = Image.merge("RGBA", (red, green, blue, alpha))
            if pillow_format == "WEBP":
                merged.save(temporary, format="WEBP", lossless=True)
            else:
                merged.save(temporary, format="PNG")
        elif pillow_format == "WEBP":
            image.save(temporary, format="WEBP", lossless=True)
        else:
            image.save(temporary, format="PNG")
        os.replace(temporary, output)
    finally:
        if temporary.exists():
            temporary.unlink()
