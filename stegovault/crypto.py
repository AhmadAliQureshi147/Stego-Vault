"""Seal a message with a password, and open it again.

The password is turned into a key with PBKDF2-HMAC-SHA256, 600,000 rounds.
The message is then encrypted with AES-256-GCM. A new salt and a new nonce
are chosen every time, so the same message does not produce the same bytes.

The header is sealed as well. If the password is wrong, or any sealed byte
has changed, opening fails and the message is not returned.
"""

from __future__ import annotations

import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

from stegovault.errors import HideError, RevealError

MAGIC = b"STGV"
VERSION = 1
SALT_LEN = 16
NONCE_LEN = 12
TAG_LEN = 16
KEY_LEN = 32
LENGTH_LEN = 4
HEADER_LEN = 4 + 1 + SALT_LEN + NONCE_LEN + LENGTH_LEN
PBKDF2_ITERATIONS = 600_000
MAX_MESSAGE_BYTES = 5_000_000

FAILURE_MESSAGE = (
    "The message could not be revealed. The password is wrong or the image was modified."
)


def derive_key(password: str, salt: bytes) -> bytes:
    """Stretch the password into a 256-bit key. The salt makes each key different."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_LEN,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(password.encode("utf-8"))


def seal(message: str, password: str) -> bytes:
    """Return the package that will be hidden in the picture."""
    plaintext = message.encode("utf-8")
    if len(plaintext) > MAX_MESSAGE_BYTES:
        raise HideError("The message is too long.")
    salt = os.urandom(SALT_LEN)
    nonce = os.urandom(NONCE_LEN)
    length = len(plaintext).to_bytes(LENGTH_LEN, "big")
    header = MAGIC + bytes([VERSION]) + salt + nonce + length
    key = derive_key(password, salt)
    encrypted = AESGCM(key).encrypt(nonce, plaintext, header)
    return header + encrypted


def open_package(payload: bytes, password: str) -> str:
    """Return the message, or raise RevealError without saying which check failed."""
    if len(payload) < HEADER_LEN + TAG_LEN:
        raise RevealError(FAILURE_MESSAGE)
    header = payload[:HEADER_LEN]
    if header[:4] != MAGIC or header[4] != VERSION:
        raise RevealError(FAILURE_MESSAGE)
    salt = header[5:21]
    nonce = header[21:33]
    length = int.from_bytes(header[33:37], "big")
    if length > MAX_MESSAGE_BYTES or len(payload) != HEADER_LEN + length + TAG_LEN:
        raise RevealError(FAILURE_MESSAGE)
    try:
        plaintext = AESGCM(derive_key(password, salt)).decrypt(
            nonce, payload[HEADER_LEN:], header
        )
        return plaintext.decode("utf-8")
    except Exception:
        raise RevealError(FAILURE_MESSAGE) from None
