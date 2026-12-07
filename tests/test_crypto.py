"""Tests for the password encryption only. No picture is used."""

from __future__ import annotations

import unittest

from stegovault.crypto import (
    FAILURE_MESSAGE,
    HEADER_LEN,
    KEY_LEN,
    PBKDF2_ITERATIONS,
    TAG_LEN,
    derive_key,
    open_package,
    seal,
)
from stegovault.errors import RevealError

MESSAGE = "The tutorial is moved to Friday."
PASSWORD = "BlueHarbour-Test-2026"


class CryptoTests(unittest.TestCase):
    def test_settings_match_the_design(self):
        self.assertEqual(KEY_LEN, 32)
        self.assertEqual(TAG_LEN, 16)
        self.assertEqual(PBKDF2_ITERATIONS, 600_000)

    def test_the_same_password_and_salt_always_make_the_same_key(self):
        salt = b"s" * 16
        self.assertEqual(derive_key(PASSWORD, salt), derive_key(PASSWORD, salt))
        self.assertEqual(len(derive_key(PASSWORD, salt)), 32)

    def test_a_different_salt_makes_a_different_key(self):
        self.assertNotEqual(derive_key(PASSWORD, b"a" * 16), derive_key(PASSWORD, b"b" * 16))

    def test_seal_then_open_returns_the_exact_message(self):
        self.assertEqual(open_package(seal(MESSAGE, PASSWORD), PASSWORD), MESSAGE)

    def test_the_plaintext_is_not_inside_the_package(self):
        self.assertNotIn(MESSAGE.encode("utf-8"), seal(MESSAGE, PASSWORD))

    def test_sealing_twice_does_not_repeat_the_bytes(self):
        first = seal(MESSAGE, PASSWORD)
        second = seal(MESSAGE, PASSWORD)
        self.assertNotEqual(first, second)
        self.assertEqual(open_package(first, PASSWORD), MESSAGE)
        self.assertEqual(open_package(second, PASSWORD), MESSAGE)

    def test_wrong_password_returns_no_message(self):
        package = seal(MESSAGE, PASSWORD)
        with self.assertRaises(RevealError) as caught:
            open_package(package, "BlueHarbour-Test-2025")
        self.assertEqual(str(caught.exception), FAILURE_MESSAGE)
        self.assertNotIn(MESSAGE, str(caught.exception))

    def test_a_flipped_ciphertext_bit_returns_no_message(self):
        package = bytearray(seal(MESSAGE, PASSWORD))
        package[HEADER_LEN + 3] ^= 0x01
        with self.assertRaises(RevealError) as caught:
            open_package(bytes(package), PASSWORD)
        self.assertEqual(str(caught.exception), FAILURE_MESSAGE)

    def test_a_changed_header_returns_no_message(self):
        package = bytearray(seal(MESSAGE, PASSWORD))
        package[10] ^= 0x01  # one bit of the salt, which is authenticated
        with self.assertRaises(RevealError) as caught:
            open_package(bytes(package), PASSWORD)
        self.assertEqual(str(caught.exception), FAILURE_MESSAGE)

    def test_a_truncated_package_returns_no_message(self):
        package = seal(MESSAGE, PASSWORD)
        with self.assertRaises(RevealError):
            open_package(package[:-1], PASSWORD)

    def test_unicode_round_trip(self):
        message = "Café — gate 4."
        self.assertEqual(open_package(seal(message, "pässwörd"), "pässwörd"), message)


if __name__ == "__main__":
    unittest.main()
