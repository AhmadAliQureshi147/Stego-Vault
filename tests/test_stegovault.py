"""Tests T1 to T13 from the StegoVault proposal."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from stegovault.engine import (
    FAILURE_MESSAGE,
    HideError,
    RevealError,
    hide,
    make_sample_picture,
    max_channel_change,
    reveal,
)

MESSAGE = "The tutorial is moved to Friday."
PASSWORD = "BlueHarbour-Test-2026"
WRONG_PASSWORD = "BlueHarbour-Test-2025"


class StegoVaultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._tmp.name)
        cls.cover = cls.root / "cover.png"
        cls.stego = cls.root / "hidden.png"
        make_sample_picture(cls.cover, 800, 600)
        cls.cover_hash = hashlib.sha256(cls.cover.read_bytes()).hexdigest()
        cls.report = hide(cls.cover, cls.stego, MESSAGE, PASSWORD, "png")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_t01_side_by_side_still_looks_like_the_cover(self):
        cover = Image.open(self.cover).convert("RGB")
        stego = Image.open(self.stego).convert("RGB")
        width, height = cover.size
        pair = Image.new("RGB", (width * 2, height))
        pair.paste(cover, (0, 0))
        pair.paste(stego, (width, 0))
        comparison = self.root / "side-by-side.png"
        pair.save(comparison, format="PNG")
        self.assertEqual(pair.size, (width * 2, height))
        self.assertLessEqual(max_channel_change(cover, stego), 1)
        self.assertTrue(comparison.is_file())

    def test_t02_plaintext_is_absent_from_the_file(self):
        raw = self.stego.read_bytes()
        self.assertNotIn(MESSAGE.encode("utf-8"), raw)

    def test_t03_wrong_password_reports_failure(self):
        with self.assertRaises(RevealError) as caught:
            reveal(self.stego, WRONG_PASSWORD)
        self.assertEqual(str(caught.exception), FAILURE_MESSAGE)

    def test_t04_correct_password_returns_the_sentence(self):
        self.assertEqual(reveal(self.stego, PASSWORD), MESSAGE)

    def test_t05_reveal_is_repeatable(self):
        first = reveal(self.stego, PASSWORD)
        second = reveal(self.stego, PASSWORD)
        self.assertEqual(first, MESSAGE)
        self.assertEqual(second, first)

    def test_t06_flipping_one_bit_reports_failure(self):
        flipped = self.root / "flipped.png"
        with Image.open(self.stego) as image:
            image.load()
            pixels = image.load()
            red, green, blue = pixels[0, 0]
            pixels[0, 0] = (red ^ 1, green, blue)
            image.save(flipped, format="PNG")
        with self.assertRaises(RevealError) as caught:
            reveal(flipped, PASSWORD)
        self.assertEqual(str(caught.exception), FAILURE_MESSAGE)

    def test_t07_jpeg_round_trip_reports_failure(self):
        jpeg = self.root / "compressed.jpg"
        restored = self.root / "from-jpeg.png"
        with Image.open(self.stego) as image:
            image.save(jpeg, format="JPEG", quality=90)
        with Image.open(jpeg) as image:
            image.save(restored, format="PNG")
        with self.assertRaises(RevealError) as caught:
            reveal(restored, PASSWORD)
        self.assertEqual(str(caught.exception), FAILURE_MESSAGE)

    def test_t08_resize_reports_failure(self):
        resized = self.root / "resized.png"
        with Image.open(self.stego) as image:
            image.resize((image.width // 2, image.height // 2)).save(resized, format="PNG")
        with self.assertRaises(RevealError) as caught:
            reveal(resized, PASSWORD)
        self.assertEqual(str(caught.exception), FAILURE_MESSAGE)

    def test_t09_lossless_png_resave_still_reveals(self):
        resaved = self.root / "resaved.png"
        with Image.open(self.stego) as image:
            image.save(resaved, format="PNG")
        self.assertEqual(reveal(resaved, PASSWORD), MESSAGE)

    def test_t10_colour_channels_change_by_at_most_one(self):
        cover = Image.open(self.cover).convert("RGB")
        stego = Image.open(self.stego).convert("RGB")
        self.assertLessEqual(max_channel_change(cover, stego), 1)
        self.assertLessEqual(self.report.max_channel_change, 1)

    def test_t11_oversized_message_writes_no_file(self):
        output = self.root / "too-big.png"
        with self.assertRaises(HideError) as caught:
            hide(self.cover, output, "A" * 200_000, PASSWORD, "png")
        self.assertIn("too small", str(caught.exception))
        self.assertFalse(output.exists())

    def test_t12_empty_password_and_empty_message_are_refused(self):
        output = self.root / "empty.png"
        with self.assertRaises(HideError) as missing_password:
            hide(self.cover, output, MESSAGE, "", "png")
        self.assertIn("password", str(missing_password.exception).lower())
        with self.assertRaises(HideError) as missing_message:
            hide(self.cover, output, "", PASSWORD, "png")
        self.assertIn("message", str(missing_message.exception).lower())
        self.assertFalse(output.exists())

    def test_t13_original_file_is_unchanged(self):
        self.assertNotEqual(self.cover.resolve(), self.stego.resolve())
        self.assertEqual(hashlib.sha256(self.cover.read_bytes()).hexdigest(), self.cover_hash)
        self.assertTrue(self.stego.is_file())

    def test_transparent_png_saved_as_webp_reveals(self):
        cover = self.root / "clear.png"
        output = self.root / "clear.webp"
        image = Image.new("RGBA", (320, 240), (0, 0, 0, 0))
        pixels = image.load()
        for y in range(240):
            for x in range(320):
                pixels[x, y] = ((x * 3) % 256, (y * 5) % 256, 180, 255 if (x + y) % 5 else 0)
        image.save(cover, format="PNG")
        hide(cover, output, MESSAGE, PASSWORD, "webp")
        self.assertEqual(reveal(output, PASSWORD), MESSAGE)

    def test_webp_round_trip_keeps_the_message(self):
        output = self.root / "hidden.webp"
        hide(self.cover, output, MESSAGE, PASSWORD, "webp")
        self.assertEqual(reveal(output, PASSWORD), MESSAGE)

    def test_jpg_output_can_be_revealed(self):
        output = self.root / "hidden.jpg"
        report = hide(self.cover, output, MESSAGE, PASSWORD, "jpg")
        self.assertTrue(report.lossy)
        self.assertNotIn(MESSAGE.encode("utf-8"), output.read_bytes())
        self.assertEqual(reveal(output, PASSWORD), MESSAGE)
        with self.assertRaises(RevealError) as caught:
            reveal(output, WRONG_PASSWORD)
        self.assertEqual(str(caught.exception), FAILURE_MESSAGE)
        with Image.open(output) as image:
            rgb = image.convert("RGB")
            saves = {
                "recompressed.jpg": {"format": "JPEG", "quality": 90},
                "web.jpg": {"format": "JPEG", "quality": 75, "subsampling": 2},
                "harsh.jpg": {"format": "JPEG", "quality": 20, "subsampling": 2},
                "progressive.jpg": {"format": "JPEG", "quality": 80, "subsampling": 2, "progressive": True},
            }
            for name, options in saves.items():
                path = self.root / name
                rgb.save(path, **options)
                self.assertEqual(reveal(path, PASSWORD), MESSAGE)
            as_png = self.root / "jpg-as-png.png"
            rgb.save(as_png, format="PNG")
        self.assertEqual(reveal(as_png, PASSWORD), MESSAGE)

    def test_jpeg_odd_size_round_trip(self):
        from stegovault.jpegstego import embed_jpeg, read_jpeg_payload

        cover = self.root / "odd.png"
        output = self.root / "odd.jpg"
        make_sample_picture(cover, 330, 250)
        payload = bytes(range(64))
        with Image.open(cover) as image:
            embed_jpeg(image.convert("RGB"), payload, output)
        self.assertEqual(read_jpeg_payload(output), payload)
        with Image.open(output) as image:
            again = self.root / "odd-again.jpg"
            image.convert("RGB").save(again, format="JPEG", quality=40, subsampling=2)
        self.assertEqual(read_jpeg_payload(again), payload)

    def test_jpeg_extension_can_be_revealed(self):
        output = self.root / "hidden.jpeg"
        hide(self.cover, output, MESSAGE, PASSWORD, "jpeg")
        self.assertEqual(reveal(output, PASSWORD), MESSAGE)


if __name__ == "__main__":
    unittest.main()
