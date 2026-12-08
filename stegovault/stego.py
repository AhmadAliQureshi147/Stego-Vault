"""Hide bytes in a picture, and read those bytes back.

Each pixel has three numbers: red, green, and blue, from 0 to 255.
This changes only the last bit of each number. The eye does not see a change of 1.

The walk starts at the top-left pixel and moves across each row.
One bit is written into red, then green, then blue.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

from stegovault.errors import HideError, RevealError
from stegovault.crypto import FAILURE_MESSAGE


def capacity_bits(width: int, height: int) -> int:
    return width * height * 3


def split_alpha(image: Image.Image) -> tuple[Image.Image, Image.Image | None]:
    """Keep the colour channels for hiding. Copy an alpha channel through untouched."""
    if image.mode == "P" and "transparency" in image.info:
        image = image.convert("RGBA")
    if image.mode == "RGBA":
        red, green, blue, alpha = image.split()
        return Image.merge("RGB", (red, green, blue)), alpha
    if image.mode == "RGB":
        return image.copy(), None
    return image.convert("RGB"), None


def embed(rgb: Image.Image, payload: bytes) -> Image.Image:
    """Replace the last bits of the picture with the payload. Other bits stay as they are."""
    needed = len(payload) * 8
    width, height = rgb.size
    if needed > capacity_bits(width, height):
        raise HideError(
            "The picture is too small for this message. Choose a larger picture or a shorter message."
        )
    bits = _bits(payload)
    pixels = rgb.load()
    index = 0
    for y in range(height):
        for x in range(width):
            if index >= needed:
                return rgb
            red, green, blue = pixels[x, y]
            channels = [red, green, blue]
            for channel in range(3):
                if index >= needed:
                    break
                channels[channel] = (channels[channel] & 0xFE) | bits[index]
                index += 1
            pixels[x, y] = tuple(channels)
    return rgb


def read_bytes(rgb: Image.Image, count: int, bit_offset: int = 0) -> bytes:
    """Read count bytes from the last bits, starting at bit_offset."""
    available = capacity_bits(*rgb.size)
    if bit_offset + count * 8 > available:
        raise RevealError(FAILURE_MESSAGE)
    pixels = rgb.load()
    start = bit_offset
    end = bit_offset + count * 8
    collected: list[int] = []
    index = 0
    for y in range(rgb.height):
        for x in range(rgb.width):
            red, green, blue = pixels[x, y]
            for value in (red, green, blue):
                if start <= index < end:
                    collected.append(value & 1)
                index += 1
                if index >= end:
                    return _pack(collected)
    raise RevealError(FAILURE_MESSAGE)


def max_channel_change(before: Image.Image, after: Image.Image) -> int:
    left = np.asarray(before)
    right = np.asarray(after)
    if left.shape != right.shape or left.size == 0:
        return 255
    return int(np.max(np.abs(left.astype(np.int16) - right.astype(np.int16))))


def _bits(payload: bytes) -> list[int]:
    bits: list[int] = []
    for byte in payload:
        for shift in range(7, -1, -1):
            bits.append((byte >> shift) & 1)
    return bits


def _pack(bits: list[int]) -> bytes:
    out = bytearray()
    for index in range(0, len(bits), 8):
        byte = 0
        for bit in bits[index:index + 8]:
            byte = (byte << 1) | bit
        out.append(byte)
    return bytes(out)
