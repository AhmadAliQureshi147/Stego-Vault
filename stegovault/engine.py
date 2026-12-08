"""Hide and Reveal for a picture file.

crypto.py seals the message. stego.py writes the sealed bytes into the picture.
This file only opens the picture, checks it is large enough, and saves a new file.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from stegovault.crypto import FAILURE_MESSAGE, HEADER_LEN, MAGIC, TAG_LEN, open_package, seal
from stegovault.errors import HideError, RevealError
from stegovault.jpegstego import embed_jpeg, is_jpeg, jpeg_capacity_bits, read_jpeg_payload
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
    "jpeg_capacity_bits",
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
    lossy = image_format in LOSSY_FORMATS
    if lossy:
        bits_available = jpeg_capacity_bits(*rgb.size)
    else:
        bits_available = capacity_bits(*rgb.size)
    needed_bytes = HEADER_LEN + len(message.encode("utf-8")) + TAG_LEN
    if needed_bytes * 8 > bits_available:
        raise HideError(
            "The picture is too small for this message. Choose a larger picture or a shorter message."
        )

    payload = seal(message, password)
    output.parent.mkdir(parents=True, exist_ok=True)
    if alpha is not None and image_format != "png":
        # WEBP rewrites colours when a file has transparency, and JPG has no
        # transparency. Lay the picture on white first, then hide in those colours.
        rgb = _flatten_on_white(rgb, alpha)
        alpha = None
    if lossy:
        # Pixel bits would be wiped by JPEG compression. Hide in the coefficients instead.
        change = embed_jpeg(rgb, payload, output)
    else:
        before = rgb.copy()
        embed(rgb, payload)
        _save_image(rgb, alpha, output, image_format)
        change = max_channel_change(before, rgb)
    return HideReport(
        output_path=output,
        bits_used=len(payload) * 8,
        bits_available=bits_available,
        image_format=image_format,
        lossy=lossy,
        max_channel_change=change,
        width=rgb.width,
        height=rgb.height,
    )


def reveal(image_path: str | Path, password: str) -> str:
    if password == "":
        raise HideError("A password is required.")
    path = Path(image_path)
    if not path.is_file():
        raise HideError("Choose a picture first.")
    if is_jpeg(path):
        return open_package(read_jpeg_payload(path), password)
    rgb, _alpha = _open_rgb(path)
    try:
        header = read_bytes(rgb, HEADER_LEN)
    except RevealError:
        return open_package(read_jpeg_payload(path), password)
    # A JPG that another program saved as PNG no longer has the colour bits.
    # The block pattern is still there, so read that instead.
    if header[:4] != MAGIC:
        return open_package(read_jpeg_payload(path), password)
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


def _flatten_on_white(rgb: Image.Image, alpha: Image.Image) -> Image.Image:
    flat = Image.new("RGB", rgb.size, (255, 255, 255))
    flat.paste(rgb, mask=alpha)
    return flat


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
        if alpha is not None:
            red, green, blue = image.split()
            merged = Image.merge("RGBA", (red, green, blue, alpha))
            if pillow_format == "WEBP":
                merged.save(temporary, format="WEBP", lossless=True, method=0)
            else:
                merged.save(temporary, format="PNG", compress_level=1)
        elif pillow_format == "WEBP":
            image.save(temporary, format="WEBP", lossless=True, method=0)
        else:
            image.save(temporary, format="PNG", compress_level=1)
        os.replace(temporary, output)
    except PermissionError as exc:
        raise HideError(
            "That folder cannot be written. Save the picture inside your home folder."
        ) from exc
    finally:
        if temporary.exists():
            temporary.unlink()
