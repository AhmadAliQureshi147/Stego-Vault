"""Hide the sealed package inside a JPEG file so a later save can still be read.

JPEG compression replaces colour values, so the last bit of red, green, and
blue does not survive a JPG save. This writes each package bit into a
low-frequency pattern of an 8×8 block. The two values of a bit sit far enough
apart that a second JPEG save still lands on the same value. Every bit is
written several times, and Reveal keeps the value most copies agree on.

PNG and WEBP do not use this path. They still use the last colour bit, so a
one-bit change in those files is still detected.
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
from PIL import Image

from stegovault.crypto import FAILURE_MESSAGE
from stegovault.errors import HideError, RevealError
from stegovault.stego import max_channel_change

# Low-frequency positions. The block average, (0, 0), is left alone.
_POSITIONS = ((1, 0), (0, 1), (2, 0), (0, 2))
# Distance between the two values of one bit. A later save can move a value
# by less than half of this without flipping the bit.
_DELTA = 48
# Repeats of the short header. Reveal always reads the header this many times.
_PREAMBLE_R = 15
# Fewest repeats of the package itself. Below this, another save can win the vote.
_MIN_R = 5
_PREAMBLE_BITS = 32
_PREAMBLE_MAGIC = 0xA55A
_TOO_SMALL = (
    "The picture is too small for this message. Choose a larger picture or a shorter message."
)

_DCT = np.empty((8, 8), dtype=np.float64)
for _k in range(8):
    _scale = np.sqrt(1 / 8) if _k == 0 else np.sqrt(2 / 8)
    for _n in range(8):
        _DCT[_k, _n] = _scale * np.cos((2 * _n + 1) * _k * np.pi / 16)


def jpeg_capacity_bits(width: int, height: int) -> int:
    """Payload bits a JPG of this size can hold and still survive another save."""
    room = _slot_count(width, height) - _PREAMBLE_BITS * _PREAMBLE_R
    return max(0, room // _MIN_R)


def embed_jpeg(rgb: Image.Image, payload: bytes, output: Path) -> int:
    """Save a JPG with the payload hidden in it. Return the largest colour change."""
    if len(payload) > 65535 or _body_repeats(_slot_count(*rgb.size), len(payload) * 8) < _MIN_R:
        raise HideError(_TOO_SMALL)

    source = np.asarray(rgb.convert("RGB"), dtype=np.float64)
    watermarked = _apply(source, payload)
    temporary = output.with_suffix(output.suffix + ".writing")
    try:
        Image.fromarray(watermarked, "RGB").save(
            temporary,
            format="JPEG",
            quality=95,
            subsampling=0,
            optimize=False,
            progressive=False,
        )
        os.replace(temporary, output)
    except HideError:
        raise
    except PermissionError as exc:
        raise HideError(
            "That folder cannot be written. Save the picture inside your home folder."
        ) from exc
    except Exception as exc:
        raise HideError("The picture could not be saved as JPG.") from exc
    finally:
        if temporary.exists():
            temporary.unlink()

    with Image.open(output) as saved:
        saved.load()
        return max_channel_change(rgb.convert("RGB"), saved.convert("RGB"))


def is_jpeg(path: Path) -> bool:
    try:
        with open(path, "rb") as handle:
            return handle.read(3) == b"\xff\xd8\xff"
    except OSError:
        return False


def read_jpeg_payload(path: Path) -> bytes:
    """Return the sealed package hidden in the picture."""
    try:
        with Image.open(path) as image:
            image.load()
            rgb = np.asarray(image.convert("RGB"), dtype=np.float64)
        slots = _read_slots(rgb)
        payload = _unframe(slots)
    except Exception:
        raise RevealError(FAILURE_MESSAGE) from None
    if payload is None:
        raise RevealError(FAILURE_MESSAGE)
    return payload


def _slot_count(width: int, height: int) -> int:
    return (width // 8) * (height // 8) * len(_POSITIONS)


def _body_repeats(slot_count: int, payload_bits: int) -> int:
    if payload_bits <= 0:
        return 0
    room = slot_count - _PREAMBLE_BITS * _PREAMBLE_R
    if room < payload_bits:
        return 0
    repeats = room // payload_bits
    if repeats % 2 == 0:
        repeats -= 1
    return repeats


def _apply(rgb: np.ndarray, payload: bytes) -> np.ndarray:
    y, cb, cr = _rgb_to_ycbcr(rgb)
    height, width = y.shape
    block_rows, block_cols = height // 8, width // 8
    cropped_h, cropped_w = block_rows * 8, block_cols * 8
    coefs = _forward((y[:cropped_h, :cropped_w] - 128))
    original = _read_raw_slots(coefs)
    targets = _targets(original, payload)
    picture = np.clip(np.rint(rgb), 0, 255)

    for _ in range(5):
        y, cb, cr = _rgb_to_ycbcr(picture)
        coefs = _forward(y[:cropped_h, :cropped_w] - 128)
        _write_slots(coefs, targets)
        marked = y.copy()
        marked[:cropped_h, :cropped_w] = np.clip(_inverse(coefs) + 128, 0, 255)
        picture = np.clip(np.rint(_ycbcr_to_rgb(marked, cb, cr)), 0, 255)

    return picture.astype(np.uint8)


def _targets(original: np.ndarray, payload: bytes) -> np.ndarray:
    header = _PREAMBLE_MAGIC.to_bytes(2, "big") + len(payload).to_bytes(2, "big")
    preamble = _spread(_bits(header), _PREAMBLE_R)
    body = _spread(_bits(payload), _body_repeats(original.size, len(payload) * 8))
    bits = np.concatenate((preamble, body))
    targets = original.copy()
    count = bits.size
    values = original[:count]
    bit_values = bits.astype(np.float64)
    levels = np.round((values / _DELTA - bit_values) / 2.0)
    targets[:count] = (2 * levels + bit_values) * _DELTA
    return targets


def _unframe(slots: np.ndarray) -> bytes | None:
    if slots.size < _PREAMBLE_BITS * _PREAMBLE_R:
        return None
    header = _pack(_majority(slots, _PREAMBLE_BITS, _PREAMBLE_R))
    if len(header) != 4 or int.from_bytes(header[:2], "big") != _PREAMBLE_MAGIC:
        return None
    length = int.from_bytes(header[2:4], "big")
    repeats = _body_repeats(slots.size, length * 8)
    if repeats < 1:
        return None
    offset = _PREAMBLE_BITS * _PREAMBLE_R
    payload = _pack(_majority(slots[offset:], length * 8, repeats))
    if len(payload) != length:
        return None
    return payload


def _read_slots(rgb: np.ndarray) -> np.ndarray:
    y, _, _ = _rgb_to_ycbcr(rgb)
    height, width = y.shape
    coefs = _forward(y[:height // 8 * 8, :width // 8 * 8] - 128)
    values = _read_raw_slots(coefs)
    return np.mod(np.rint(values / _DELTA), 2).astype(np.uint8)


def _forward(region: np.ndarray) -> np.ndarray:
    blocks = region.reshape(region.shape[0] // 8, 8, region.shape[1] // 8, 8).swapaxes(1, 2)
    return np.einsum("ui,abij,vj->abuv", _DCT, blocks, _DCT, optimize=True)


def _inverse(coefs: np.ndarray) -> np.ndarray:
    blocks = np.einsum("ui,abuv,vj->abij", _DCT, coefs, _DCT, optimize=True)
    return np.ascontiguousarray(blocks.swapaxes(1, 2).reshape(coefs.shape[0] * 8, coefs.shape[1] * 8))


def _read_raw_slots(coefs: np.ndarray) -> np.ndarray:
    parts = [coefs[:, :, row, col] for row, col in _POSITIONS]
    return np.stack(parts, axis=-1).reshape(-1)


def _write_slots(coefs: np.ndarray, values: np.ndarray) -> None:
    block_rows, block_cols = coefs.shape[:2]
    count = block_rows * block_cols * len(_POSITIONS)
    stacked = np.asarray(values[:count], dtype=np.float64).reshape(block_rows, block_cols, len(_POSITIONS))
    for index, (row, col) in enumerate(_POSITIONS):
        coefs[:, :, row, col] = stacked[:, :, index]


def _spread(bits: np.ndarray, repeats: int) -> np.ndarray:
    count = bits.size * repeats
    index = np.arange(count)
    return bits[index % bits.size]


def _majority(slots: np.ndarray, nbits: int, repeats: int) -> np.ndarray:
    grouped = slots[:nbits * repeats].reshape(repeats, nbits)
    return (grouped.sum(axis=0) > (repeats / 2)).astype(np.uint8)


def _bits(payload: bytes) -> np.ndarray:
    raw = np.frombuffer(payload, dtype=np.uint8)
    return ((raw[:, None] >> np.arange(7, -1, -1)) & 1).reshape(-1)


def _pack(bits: np.ndarray) -> bytes:
    grouped = np.asarray(bits, dtype=np.uint8).reshape(-1, 8)
    weights = 1 << np.arange(7, -1, -1)
    return bytes(np.sum(grouped * weights, axis=1, dtype=np.uint16).tolist())


def _rgb_to_ycbcr(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    red, green, blue = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    y = 0.299 * red + 0.587 * green + 0.114 * blue
    cb = 128 - 0.168736 * red - 0.331264 * green + 0.5 * blue
    cr = 128 + 0.5 * red - 0.418688 * green - 0.081312 * blue
    return y, cb, cr


def _ycbcr_to_rgb(y: np.ndarray, cb: np.ndarray, cr: np.ndarray) -> np.ndarray:
    cb_shift = cb - 128
    cr_shift = cr - 128
    red = y + 1.402 * cr_shift
    green = y - 0.344136 * cb_shift - 0.714136 * cr_shift
    blue = y + 1.772 * cb_shift
    return np.stack((red, green, blue), axis=-1)
