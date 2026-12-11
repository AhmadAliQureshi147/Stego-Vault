# StegoVault code guide

Read `README.md` first for the idea. This file is the code, one file at a time.

Each file is a heading. Each function is a subheading. Under the function you get the code, then what each line does, and why that line is there instead of a simpler choice.

The example throughout is the message `hi`, the password `cat`, and the picture `holiday.png`. The new file is `holiday-encrypted-with-stegovault.png`.

The window does not lock the message itself. It calls `engine.py`. That file calls `crypto.py` to lock `hi`, then `stego.py` or `jpegstego.py` to hide the locked bytes.

## errors.py

Two kinds of failure, so the window can show a sentence instead of a crash.

### HideError

```python
class HideError(Exception):
    """The picture was not written. The user can fix the cause."""
```

- `class HideError` — Hide did not save a file. The user can fix it: type a password, pick a bigger picture, or choose a folder they can write.

Why a separate error, and not one error for everything? Hide failed before a file existed. Reveal failed while reading a file that does exist. The window needs to tell those apart.

### RevealError

```python
class RevealError(Exception):
    """The message stayed hidden. Wrong password and a changed picture use one sentence."""
```

- `class RevealError` — the message stayed hidden.

Why the same sentence for a wrong password and a changed picture? If the program said "wrong password", a guessing program would know the picture is intact and only the password is bad. One sentence gives it nothing extra to go on.

## crypto.py

This file only locks and unlocks. It never opens a picture. That split is deliberate: the tests can check the lock with no picture at all.

### Why these values, and not something simpler

**Why not store the password in the picture?** Then anyone who has the picture has the password. The lock would be a diary with the key taped to the cover. The password is stirred into a key in memory and then forgotten. Forget the password and the message cannot be opened. There is no copy to look up.

**Why a salt, and why 16 bytes?** The password `cat` alone would always make the same key. A list of common passwords could be turned into keys once and reused on every picture. The salt is 16 random bytes, new every Hide, and it is stored in the package so Reveal can stir the same way. Two hides of `cat` get two different keys. Why not 2 bytes? Two bytes is only 65,536 possibilities, small enough to precompute. Sixteen bytes is far too many for that list.

**Why a nonce, and why 12 bytes?** AES-GCM may use a key with a given ticket only once. The nonce is that ticket, 12 bytes, which is the size AES-GCM expects. A new nonce every Hide means the same sentence does not come out as the same bytes. Why not skip it? Reusing a ticket with the same key breaks this kind of lock.

**Why 600,000 rounds, and not 1?** One stir of `cat` is instant, so a program could try millions of passwords. Six hundred thousand stirs make each guess slow. That pause in the window is this stirring, not the picture being drawn. Why not 10? Still too fast. Why not many millions? The window would sit there much longer. 600,000 is the number this project commits to, and the tests check that it stays 600,000.

**Why AES-256, and not a homemade scramble?** A homemade scramble, such as shifting every letter by one, is undone in an afternoon. AES is a standard lock. 256 is the key length: 32 bytes. A bike lock with 1 dial has 10 choices. Two dials have 100. This key is in a much larger league. Why not AES-128? 128 is also a real AES size. This project uses the longer key.

**Why GCM, and not encryption alone?** Encryption alone scrambles `hi`. It does not notice if someone changes one scrambled byte. GCM also writes a 16-byte wax seal. On Reveal the seal is checked before any sentence is shown. A wrong password and one changed byte both break the seal.

### Settings

```python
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
```

- `MAGIC = b"STGV"` — marks this package as StegoVault. Why a marker? Reveal must refuse a normal photo that happens to have random faint marks. Why not the word `STEGO` in readable text? A readable word would show up in a search of the file. These four bytes are hidden with the rest.
- `VERSION = 1` — if the layout ever changes, old pictures can be rejected instead of misread.
- `SALT_LEN = 16` — see the salt reason above.
- `NONCE_LEN = 12` — the ticket size AES-GCM expects.
- `TAG_LEN = 16` — the wax seal. Why 16? That is the full seal AES-GCM produces. A shorter seal would be easier to forge.
- `KEY_LEN = 32` — 256 bits.
- `LENGTH_LEN = 4` — room to say how long the message is, up to the maximum below.
- `HEADER_LEN` — 4 + 1 + 16 + 12 + 4 = 37. The first 37 bytes are the header.
- `PBKDF2_ITERATIONS = 600_000` — the slow stir. The tests require this exact number.
- `MAX_MESSAGE_BYTES = 5_000_000` — a guard so a broken length cannot ask the program to build a huge message.
- `FAILURE_MESSAGE` — one sentence for every failed open.

### derive_key

```python
def derive_key(password: str, salt: bytes) -> bytes:
    """Stretch the password into a 256-bit key. The salt makes each key different."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_LEN,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(password.encode("utf-8"))
```

- `def derive_key(password, salt)` — `cat` plus this picture's salt goes in. A 32-byte key comes out. The lock uses that key, not the letters.
- `PBKDF2HMAC` — the recipe that stirs a password into a key. Why not `cat` itself as the key? AES needs a fixed-size key, and three letters are too short and too guessable.
- `algorithm=hashes.SHA256()` — the fingerprint inside each stir. The same input always gives the same fingerprint, and the fingerprint cannot be turned back into `cat`. Why SHA-256? It is the standard fingerprint this key recipe uses. Why not MD5? MD5 is an old fingerprint that is no longer trusted.
- `length=KEY_LEN` — ask for 32 bytes, matching AES-256.
- `salt=salt` — without this, every `cat` would make the same key.
- `iterations=PBKDF2_ITERATIONS` — 600,000 stirs. This line is the pause.
- `password.encode("utf-8")` — letters become bytes. `cat` and `cat ` with a space are different bytes, so they become different keys.
- `return kdf.derive(...)` — the key. It is not written into the picture.

### seal

```python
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
```

Example: `seal("hi", "cat")`.

- `plaintext = message.encode("utf-8")` — `hi` becomes bytes. Why UTF-8? So `Café` survives, not only English letters.
- `if len(plaintext) > MAX_MESSAGE_BYTES` — refuse a huge message before any work.
- `raise HideError` — the window can say why. No package is returned.
- `salt = os.urandom(16)` — a fresh salt. Why random, not a counter like 1, 2, 3? A counter is predictable. Random is not.
- `nonce = os.urandom(12)` — a fresh ticket. The next Hide of `hi` with `cat` does not produce the same bytes.
- `length = ...to_bytes(4, "big")` — store how long `hi` is. Why store it? Reveal must know where the locked message ends. `"big"` means the usual network order of those four bytes, so every computer reads the same length.
- `header = MAGIC + version + salt + nonce + length` — 37 bytes. The salt and nonce are stored because they are not secret. Reveal needs them. The password is not in this header.
- `key = derive_key(password, salt)` — the slow line.
- `AESGCM(key).encrypt(nonce, plaintext, header)` — lock `hi`, and seal the header too. Why seal the header? Otherwise someone could change the salt and the program would not notice until it built the wrong key. Sealing the header means a changed salt fails the wax seal.
- `return header + encrypted` — the package that will be hidden. `encrypted` already includes the 16-byte seal.

### open_package

```python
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
```

- `if len(payload) < 37 + 16` — shorter than a header plus a seal. It cannot be ours. Why fail closed? Guessing at a short file could show garbage as if it were the message.
- `header = payload[:37]` — split off the header.
- `header[:4] != b"STGV"` — not our marker. A holiday photo with no message fails here, or later, with the same sentence.
- `header[4] != 1` — a future layout we do not know. Refuse it rather than misread it.
- `salt = header[5:21]` — bytes 5 through 20. Needed to rebuild the key. Not a password.
- `nonce = header[21:33]` — the ticket. Needed to open this particular lock.
- `length = int.from_bytes(header[33:37], "big")` — the same four-byte length `seal` wrote.
- `len(payload) != HEADER_LEN + length + TAG_LEN` — the file must be exactly header + locked message + seal. Why exact? A file with extra or missing bytes was cut or padded. Do not try to guess.
- `derive_key(password, salt)` — stir the typed password with the stored salt. `cat` rebuilds the original key. `dog` builds a different key.
- `.decrypt(nonce, payload[37:], header)` — check the seal over the locked bytes and the header. Only then return the text.
- `return plaintext.decode("utf-8")` — bytes back into `hi`.
- `except Exception: raise RevealError` — wrong key or broken seal. Why one `except`? So both failures look the same. `from None` hides the inner lock error, which would otherwise hint at which check failed.

## stego.py

PNG and WEBP. Why not hide the readable sentence? Searching the file for `hi` would find it. Why not hide the password? Same reason. This file hides the locked package from `seal`, and it changes the picture so little that it still looks like the original.

Why the last colour mark, and not a bright dot in the corner? A bright dot is obvious. The last mark is the difference between colour 100 and colour 101. The eye does not see a change of 1. Why not change a bigger mark? The picture would start to look speckled, and the tests require that no colour changes by more than 1.

### capacity_bits

```python
def capacity_bits(width: int, height: int) -> int:
    return width * height * 3
```

- `width * height * 3` — one mark each on red, green, and blue. Why three, not one? One mark per pixel would waste two colours and fit a shorter message.

### split_alpha

```python
def split_alpha(image):
    if image.mode == "P" and "transparency" in image.info:
        image = image.convert("RGBA")
    if image.mode == "RGBA":
        red, green, blue, alpha = image.split()
        return Image.merge("RGB", (red, green, blue)), alpha
    if image.mode == "RGB":
        return image.copy(), None
    return image.convert("RGB"), None
```

- Palette pictures with a see-through colour are turned into normal colour first. Why? The hiding walk expects red, green, and blue, not a colour-table index.
- `RGBA` is split. The see-through layer is returned untouched. Why not hide in that layer? Changing it can punch visible holes, or a later save can throw it away.
- `RGB` has no see-through layer.
- Anything else, such as grey, is turned into colour so the same walk can run.

### embed

```python
def embed(rgb, payload):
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
```

- `needed = len(payload) * 8` — one byte is eight marks. Why check before writing? So a too-small picture is refused and no half-written picture is saved.
- `bits = _bits(payload)` — the locked package as 0s and 1s.
- `for y` then `for x` — top-left, across the row. Why a fixed walk? Reveal must visit the pixels in the same order or it reads nonsense.
- `if index >= needed: return` — stop when the package is finished. Why not touch every pixel? The rest of the picture stays exactly as it was, and the work finishes sooner.
- `& 0xFE` clears the last mark. `| bits[index]` sets it to the next bit of the package. Example: colour 100 is even, last mark 0. Writing a 1 makes it 101. Writing a 0 leaves it 100. Why not replace the whole colour? The picture would no longer look like the original.
- `pixels[x, y] = tuple(channels)` — put the pixel back.

### read_bytes

```python
def read_bytes(rgb, count, bit_offset=0):
    if bit_offset + count * 8 > capacity_bits(*rgb.size):
        raise RevealError(FAILURE_MESSAGE)
    pixels = rgb.load()
    start = bit_offset
    end = bit_offset + count * 8
    collected = []
    index = 0
    for y in range(rgb.height):
        for x in range(rgb.width):
            for value in pixels[x, y]:
                if start <= index < end:
                    collected.append(value & 1)
                index += 1
                if index >= end:
                    return _pack(collected)
    raise RevealError(FAILURE_MESSAGE)
```

- `bit_offset` — skip marks already read. The 37-byte header is read first. The rest starts at mark `37 * 8`. Why not read the whole picture every time? The header tells us how many bytes follow, so we stop there.
- `value & 1` — keep only the last mark. Why not the whole colour? The message was never stored in the other marks.
- `_pack` — eight marks become one byte, in the same order `_bits` used.
- The final `raise` — the picture ended before enough marks. Treat it as a bad file, not as a partial message. Why not return what we have? A partial message could look like a real sentence.

### max_channel_change

```python
def max_channel_change(before, after) -> int:
    left = np.asarray(before)
    right = np.asarray(after)
    if left.shape != right.shape or left.size == 0:
        return 255
    return int(np.max(np.abs(left.astype(np.int16) - right.astype(np.int16))))
```

- Compares every colour before and after. The window shows this number. For PNG it is 0 or 1. Why check at all? So we can prove the picture was not visibly repainted. Why 255 when the sizes differ? That is the largest a colour can change, and it means "these are not the same picture".

### _bits and _pack

```python
def _bits(payload: bytes) -> list[int]:
    bits = []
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
```

- `range(7, -1, -1)` — take the highest bit first. Why a fixed order? `_pack` builds the byte in that same order. If one walked the other way, Reveal would not get `hi` back.
- `_pack` groups marks by eights and rebuilds each byte.

## jpegstego.py

Why a second hider? Saving a JPG is like photocopying the poster. The faint mark of 100 versus 101 disappears. Why not use the faint marks anyway? Reveal would fail as soon as the JPG was saved, including the save StegoVault itself just did.

So this file writes each bit as a stronger pattern inside 8×8 blocks, and writes it several times. On Reveal, the value most copies agree on wins. Why several copies, not one? One copy can be nudged by another save. Five or more copies can outvote one nudge. Why not use this pattern for PNG too? A PNG with faint marks notices a one-mark tamper. The JPG pattern is built to survive a save, so it is the wrong tool when you want tamper detection.

### jpeg_capacity_bits

```python
def jpeg_capacity_bits(width, height) -> int:
    room = _slot_count(width, height) - _PREAMBLE_BITS * _PREAMBLE_R
    return max(0, room // _MIN_R)
```

- `_slot_count` — how many pattern slots the 8×8 blocks give. Four spots per block, not the whole block. Why not every spot? The busy, detailed spots are the first a JPG save throws away. The calm spots survive.
- Subtract 15 copies of a 32-bit header. Why a repeated header? Reveal has to find the message length even after another save.
- `// _MIN_R` — the message itself is repeated at least 5 times. That is why a JPG bar fills up sooner than a PNG bar for the same `hi`.

### embed_jpeg

```python
def embed_jpeg(rgb, payload, output) -> int:
    if len(payload) > 65535 or _body_repeats(...) < 5:
        raise HideError("The picture is too small for this message. ...")
    watermarked = _apply(np.asarray(rgb.convert("RGB"), dtype=np.float64), payload)
    temporary = output.with_suffix(output.suffix + ".writing")
    Image.fromarray(watermarked, "RGB").save(
        temporary, format="JPEG", quality=95, subsampling=0,
        optimize=False, progressive=False,
    )
    os.replace(temporary, output)
    return max_channel_change(rgb.convert("RGB"), Image.open(output).convert("RGB"))
```

- `len(payload) > 65535` — the JPG header stores the length in two bytes. A longer package cannot be described. Why not four bytes, like PNG? The JPG header is kept short so it can be repeated many times.
- `_apply` — write the pattern.
- `quality=95` and `subsampling=0` — save gently, and do not shrink the colour detail. Why not quality 5? A harsh save can still knock the pattern over. The tests show a later save down to a fairly low quality still works. A brutal one does not.
- `.writing` then `os.replace` — same idea as PNG: do not leave a half-written file with the final name.
- `max_channel_change` — JPG may move colours by more than 1. That is expected. The faint-mark rule of "at most 1" is only for PNG.

### is_jpeg and read_jpeg_payload

```python
def is_jpeg(path) -> bool:
    with open(path, "rb") as handle:
        return handle.read(3) == b"\xff\xd8\xff"

def read_jpeg_payload(path) -> bytes:
    rgb = np.asarray(Image.open(path).convert("RGB"), dtype=np.float64)
    payload = _unframe(_read_slots(rgb))
    if payload is None:
        raise RevealError(FAILURE_MESSAGE)
    return payload
```

- The three bytes `\xff\xd8\xff` are how a JPEG file begins. Why not trust the name `.jpg`? Someone can rename a JPEG to `.png`. The bytes do not lie.
- `_read_slots` reads the pattern from the saved picture, not from notes stored beside it. Why from the picture? A later save builds a new file. Only a pattern that survives in the pixels is still there.
- `_unframe` returns nothing when the repeated header is missing. That becomes the usual failure sentence, not a crash.

### _spread, _majority, and _apply

```python
def _spread(bits, repeats):
    index = np.arange(bits.size * repeats)
    return bits[index % bits.size]

def _majority(slots, nbits, repeats):
    grouped = slots[:nbits * repeats].reshape(repeats, nbits)
    return (grouped.sum(axis=0) > (repeats / 2)).astype(np.uint8)

def _apply(rgb, payload):
    y, cb, cr = _rgb_to_ycbcr(rgb)
    block_rows, block_cols = y.shape[0] // 8, y.shape[1] // 8
    coefs = _forward(y[:block_rows * 8, :block_cols * 8] - 128)
    targets = _targets(_read_raw_slots(coefs), payload)
    picture = np.clip(np.rint(rgb), 0, 255)
    for _ in range(5):
        # write the targets, turn the blocks back into a picture, repeat
        ...
    return picture.astype(np.uint8)
```

- `_spread` — copy every bit. Header 15 times, message at least 5. Why odd repeats for the message? A tie cannot happen as easily. More than half the copies must agree.
- `_majority` — count the copies. More than half saying 1 means the bit is 1.
- `_rgb_to_ycbcr` — separate brightness from colour. JPG keeps brightness more carefully, so the pattern is written there. Why not write it in the red channel? A JPG save is allowed to blur colour more than brightness.
- `// 8` — JPEG itself thinks in 8×8 blocks. Why fight that? A pattern lined up with those blocks survives a save. A pattern on single pixels does not.
- The loop of 5 — write, convert back to a picture, write again. Why repeat? The first write can shift a little when it is turned back into colours. Five passes land on values that survive the real JPG save.
- Resize fails on purpose. The blocks no longer sit on the same grid, so the votes are reading the wrong places. Why not try to survive resize? That would mean giving up the grid JPG uses, and this method is built on that grid.

## engine.py

Why a middle file, and not call `seal` from the window? The window, the command line, and the tests must do the same Hide. One function means one set of rules: do not touch the original, refuse an empty password, measure the picture before writing.

### hide

```python
def hide(cover_path, output_path, message, password, image_format="png"):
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
    if image_format in ("jpg", "jpeg"):
        bits_available = jpeg_capacity_bits(*rgb.size)
    else:
        bits_available = capacity_bits(*rgb.size)
    needed_bytes = HEADER_LEN + len(message.encode("utf-8")) + TAG_LEN
    if needed_bytes * 8 > bits_available:
        raise HideError("The picture is too small for this message. ...")
    payload = seal(message, password)
    if alpha is not None and image_format != "png":
        rgb = _flatten_on_white(rgb, alpha)
    if image_format in ("jpg", "jpeg"):
        change = embed_jpeg(rgb, payload, output)
    else:
        before = rgb.copy()
        embed(rgb, payload)
        _save_image(rgb, alpha, output, image_format)
        change = max_channel_change(before, rgb)
    return HideReport(output_path=output, bits_used=len(payload) * 8, ...)
```

Example: `hide("holiday.png", "holiday-encrypted-with-stegovault.png", "hi", "cat", "png")`.

- Empty password or empty message — stop before touching the disk. Why not invent a default password? A default would be a password everyone knows.
- `normalize_format` — accept `PNG`, `.jpg`, and `jpeg`. Refuse `gif`. Why not GIF? GIF has too few colours for the faint-mark trick, and it is not one of the three formats this project promises.
- `cover == output` — saving on top of `holiday.png` is refused. Why? A failed Hide must not destroy the only copy of the photo.
- Room check happens before `seal`. Why before the slow stir? A too-small picture should fail at once, not after a pause.
- `needed_bytes` counts the header and the seal, not only `hi`. Why? Those bytes are hidden too. Forgetting them would hide a package that does not fit.
- `seal` — the only place the password becomes a key.
- `_flatten_on_white` for see-through WEBP and JPG. Why? A lossless WEBP save rewrites colours when a picture is see-through, which would erase the faint marks. White behind the picture makes the colours stable. PNG can keep the see-through layer because its save does not do that.
- JPG calls `embed_jpeg`. PNG and WEBP call `embed`. Why the branch? The faint marks do not survive JPG, and the block pattern is the wrong tool for a tamper-evident PNG.
- `HideReport` — the window needs the new path and the colour change. It does not need the password back. The password is not in the report.

### reveal

```python
def reveal(image_path, password):
    if password == "" or not Path(image_path).is_file():
        raise HideError("...")
    if is_jpeg(path):
        return open_package(read_jpeg_payload(path), password)
    rgb, _alpha = _open_rgb(path)
    try:
        header = read_bytes(rgb, HEADER_LEN)
    except RevealError:
        return open_package(read_jpeg_payload(path), password)
    if header[:4] != b"STGV":
        return open_package(read_jpeg_payload(path), password)
    length = int.from_bytes(header[33:37], "big")
    rest = read_bytes(rgb, length + TAG_LEN, HEADER_LEN * 8)
    return open_package(header + rest, password)
```

- A file that starts with JPEG bytes uses the block reader. Why look at the bytes? The name might be wrong.
- Faint marks that start with `STGV` stay on the PNG path, even if one later mark is flipped. Why not fall through to the JPG reader? That would hide tampering. The seal must fail instead. That is test T6.
- Marks that do not start with `STGV` try the JPG pattern. Why? A StegoVault JPG that another program saved as PNG no longer has the faint marks, but the block pattern can still be there.
- `open_package` is the only unlock. Why not a second decrypt here? Two unlocks would drift apart.

### make_sample_picture

```python
def make_sample_picture(path, width=960, height=640):
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (width, height))
    # paint a smooth colour that changes across the picture
    image.save(destination, format="PNG")
    return destination
```

- The sample button needs a picture when the `samples` folder is empty. Why generate one, instead of shipping a photo? A generated picture has no private content, and the button still works after the samples were deleted.
- 960 by 640 is large enough for a short message and small enough to appear instantly. Nothing is hidden in it until you press Hide.

## gui.py

Why the window does not call AES itself: the buttons would become a second copy of the rules. They only collect three things, the picture, the message, and the password, then call `engine`.

### Suggested file name

```python
stem = self.cover_path.stem
marker = "-encrypted-with-stegovault"
if stem.endswith(marker):
    stem = stem[: -len(marker)]
suggested = self.cover_path.with_name(f"{stem}{marker}{suffix}")
```

- `holiday.png` is offered as `holiday-encrypted-with-stegovault.png`. Why that ending? So a folder of photos shows which file carries a StegoVault message. Why let you change it? The name is a label for you, not part of the lock. Reveal does not look at the file name. It looks at the bytes.
- `endswith(marker)` — hiding again must not produce `...-encrypted-with-stegovault-encrypted-with-stegovault.png`.

### _hide_worker

```python
def _hide_worker(self, cover, output, message, password, image_format, job):
    try:
        report = hide(cover, output, message, password, image_format)
    except (HideError, OSError) as exc:
        self.after(0, lambda: self._finish_error(str(exc), job))
        return
    if job != self._job_id:
        _discard_output(output)
        return
    self.after(0, lambda: self._finish_hide(report, job))
```

- `hide(...)` runs on a side thread. Why? The 600,000 stirs would freeze the window if they ran on the same thread that draws buttons.
- `job` is a ticket. Stop changes the ticket. Why a ticket, and not killing the stir halfway? The stir cannot be cut in half. The window can still ignore the result and delete the file.
- `_discard_output` — a cancelled run must not leave a picture behind. Why delete it? The status line says nothing was saved. The file should match that sentence.

### _finish_hide and the 10-second clear

```python
def _finish_hide(self, report, job):
    if job != self._job_id:
        _discard_output(report.output_path)
        return
    self._set_status(f"Encrypted with StegoVault and saved in {report.output_path}")
    self._schedule_clear()

def _schedule_clear(self):
    self._clear_after = self.after(10000, self._clear_secrets)

def _clear_secrets(self):
    self.message.delete("1.0", "end")
    self.password.delete(0, "end")
```

- The status line keeps the full path. Why the full path, not only the file name? So you can find the folder you chose. That line stays until the next Hide or Reveal.
- The picture stays on screen. Why not clear the picture? It does not show the sentence. The sentence was the secret.
- `after(10000)` — 10 seconds, then the message box and the password box are emptied. Why clear them? A person looking at the screen later should not see `hi` and `cat`. Why 10 seconds, not immediately? You get a moment to check what you typed. Why not clear the file? The file is the point of Hide. It stays on disk.
- Typing during the 10 seconds cancels the clear. Why? The new letters are a new message, not the old secret being wiped by a timer.

### _finish_reveal

```python
def _finish_reveal(self, message, job):
    if job != self._job_id:
        return
    self.message.delete("1.0", "end")
    self.message.insert("1.0", message)
    self._set_status("The message was revealed. It stays on screen.")
```

- The sentence is inserted and left there. Why not the same 10-second clear as Hide? Reveal's job is to let you read the sentence. Clearing it at once would defeat that. Hide already has the sentence in a file, so the screen copy can go.

### _stop

```python
def _stop(self):
    if not self.busy:
        return
    self._job_id += 1
    self._set_status("Stopped. Nothing was saved.")
```

- Why change a number instead of destroying the thread? The stir cannot be stopped mid-way. Changing the ticket makes the later result unwanted. The button is enabled only while work is running, so Stop does nothing if you are idle.

### The thin bar

```python
message = self.message.get("1.0", "end-1c").strip()
if message == "":
    self.capacity.set(0)
    return
needed = (HEADER_LEN + len(message.encode("utf-8")) + TAG_LEN) * 8
```

- The bar reads the box, not the picture. Why not scan the picture for an old message? That would look like the program had found leftover secrets, and an empty box would still show a number. An empty box is 0.
- `needed` adds the 37-byte header and the 16-byte seal. Why show that, not only the letters of `hi`? Those extra bytes are hidden too, and they are what can make a tiny picture fail.
- JPG uses `jpeg_capacity_bits`. The same `hi` is a larger share of a JPG because each bit is stored several times. Why tell you? So the red "too small" warning matches what Hide will actually do.

## cli.py

### main

```python
def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.command is None:
        from stegovault.gui import run_app
        run_app()
        return 0
    try:
        if args.command == "hide":
            report = hide(args.cover, args.output, args.message, args.password, args.format)
            print(f"Saved {report.output_path}")
            return 0
        print(reveal(args.image, args.password))
        return 0
    except (HideError, RevealError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
```

- No extra words opens the window. Why the same `hide` and `reveal` as the buttons? A command and a click must not drift into two different locks.
- `return 0` means success. `return 1` means the sentence in `HideError` or `RevealError`. Why a number? Another program can see failure without reading the sentence.
- `__main__.py` only calls this `main`. That is why `python -m stegovault` works. Why a tiny file? Python looks for `__main__.py` when you run a folder as a module.

`build_parser` defines the words `--cover`, `--output`, `--message`, `--password`, `--format`, and `--image`. `--format` defaults to `png`.

## tests/test_crypto.py

No picture. It locks and unlocks in memory.

Why these tests exist: a later edit must not quietly drop the 600,000 stirs, or start returning `hi` when the password is wrong.

- The iteration count must equal `600_000`. Why lock the number in a test? So a "make it faster" change cannot slip through unnoticed.
- `open_package(seal(message, password), password)` must return the same sentence. Accented text such as `Café` is included, because UTF-8 was a choice in `seal`.
- Sealing twice must not produce the same bytes. Why? That proves the salt and nonce are fresh.
- A wrong password, one flipped locked byte, a changed header, and a package missing its last byte must all raise `RevealError` and must not include the sentence in the error.

## tests/test_stegovault.py

Pictures. These are T1–T13 in `README.md`.

Why test the picture separately from the lock? A correct lock can still be hidden in a way that shows the sentence, or that a JPG save destroys. T2 checks the sentence is not readable in the file. T6 flips one faint mark and expects failure. T7 saves a protected PNG as JPG and expects failure, while a JPG made by Hide must still open. T10 expects no colour to move by more than 1 on a PNG. T13 expects the original file to be unchanged. Those are the reasons the code is shaped the way it is.

## run.bat and run.sh

They do not hide a message. Why are they here? Another person should be able to unzip the folder and start the program without installing libraries by hand.

- Find Python 3.11 or newer. Why 3.11? The code uses syntax from that version.
- Create `.venv` in the folder. Why a local folder, not the system Python? Their other projects keep their own libraries.
- Install `requirements.txt` if Pillow, cryptography, CustomTkinter, or numpy is missing. Why those? Pillow opens pictures, cryptography does AES and PBKDF2, CustomTkinter draws the window, numpy does the JPG blocks and the colour comparison.
- Run `python -m stegovault`.
- On Windows, if Python is missing, `run.bat` tries to install Python 3.12 with winget. On Linux, Python itself must already be installed. If the window toolkit is missing, `run.sh` prints the install command instead of failing with a raw import error.
