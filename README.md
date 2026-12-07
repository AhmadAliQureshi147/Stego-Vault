# StegoVault

StegoVault is a desktop program that protects one short private message. It encrypts the message with a password, then hides the encrypted bytes in a picture. The picture still looks like the original. The password is not stored in the file. Only the same password can read the message back.

PNG and WEBP keep the hidden bits. JPG compression removes them, so Reveal on a JPG file fails.

## How the program is split

```mermaid
flowchart LR
    User[User]
    Window[Window and command line]
    Engine[engine.py]
    Crypto[crypto.py]
    Stego[stego.py]
    Picture[New picture file]

    User --> Window
    Window --> Engine
    Engine --> Crypto
    Engine --> Stego
    Crypto --> Engine
    Stego --> Engine
    Engine --> Picture
```

| File | Job |
| --- | --- |
| `stegovault/gui.py` | The desktop window. It collects the picture, the message, and the password. |
| `stegovault/cli.py` | The same Hide and Reveal actions from the command line. |
| `stegovault/engine.py` | Opens the picture, checks the size, saves a new file, and never changes the original. |
| `stegovault/crypto.py` | Turns the password into a key, encrypts the message, and decrypts it again. |
| `stegovault/stego.py` | Hides those encrypted bytes in the last bit of red, green, and blue, and reads them back. |

## Hide

```mermaid
flowchart TD
    A[Picture, message, and password] --> B{Password and message present?}
    B -->|No| X[Stop and say what is missing]
    B -->|Yes| C{Picture large enough?}
    C -->|No| Y[Stop and do not write a file]
    C -->|Yes| D[New salt and new nonce]
    D --> E[PBKDF2 makes a 256-bit key]
    E --> F[AES-256-GCM encrypts the message]
    F --> G[Hide the sealed package in the picture]
    G --> H[Save a new PNG, WEBP, or JPG]
    H --> I[Original picture is unchanged]
```

Encryption happens in memory when Hide is pressed. The steps in `crypto.py` are:

1. A new 16-byte salt and a new 12-byte nonce are chosen. They are not secret. They are stored in the package so Reveal can use the same values.
2. PBKDF2-HMAC-SHA256 turns the password and the salt into a 256-bit key. It runs 600,000 times so guessing passwords is slow.
3. AES-256-GCM encrypts the message with that key and produces a 16-byte authentication tag.
4. The header is sealed together with the message. The header is the marker `STGV`, the version, the salt, the nonce, and the length.

The sealed package looks like this:

| Field | Size | Role |
| --- | --- | --- |
| Magic `STGV` | 4 bytes | Marks a StegoVault picture |
| Version | 1 byte | Layout of this package |
| Salt | 16 bytes | Used by PBKDF2. New on every Hide |
| Nonce | 12 bytes | Used by AES-GCM. New on every Hide |
| Length | 4 bytes | How many ciphertext bytes follow |
| Ciphertext | Same length as the message | The encrypted message |
| Tag | 16 bytes | Checked before any message is shown |

`stego.py` then walks the picture from the top-left, left to right, one row at a time. It writes one package bit into the last bit of red, then green, then blue. Changing that bit moves the colour by at most 1, which the eye does not see.

## Reveal

```mermaid
flowchart TD
    A[Protected picture and password] --> B[Read the hidden bits back]
    B --> C{Marker, version, and length valid?}
    C -->|No| F[One failure sentence]
    C -->|Yes| D[PBKDF2 makes the key from the password and the stored salt]
    D --> E{AES-GCM tag valid?}
    E -->|No| F
    E -->|Yes| G[Show the exact message]
```

Decryption happens when Reveal is pressed. The program reads the hidden bits, rebuilds the package, and asks AES-GCM to open it. The tag check covers the header and the ciphertext. A wrong password and a changed picture both fail that check, so both show the same sentence:

> The message could not be revealed. The password is wrong or the image was modified.

The program does not say which of those two causes it was.

## Checks before a file is written

Hide stops, and writes nothing, when:

- the password box is empty
- the message box is empty
- the chosen file is not a picture
- the new file name is the same as the original
- the picture is too small for the message
- the format is not PNG, WEBP, or JPG

The capacity bar in the window uses the same size check. It turns red when the message needs more bits than the picture has. The bits available are width × height × 3.

## Checks when the message is read back

Reveal accepts the message only when all of these are true:

- the hidden bytes start with `STGV` and version 1
- the length fits the package
- the password produces the key that matches the tag
- the header and the ciphertext are still the bytes Hide wrote

Any other result is a failure. A normal PNG or lossless WEBP save still passes, because those saves keep the pixels. JPG, resize, and a flipped hidden bit fail.

## Picture formats

| Format | Result |
| --- | --- |
| PNG | Pixels stay. Reveal returns the message. |
| WEBP | Saved without loss. Reveal returns the message. |
| JPG | Compression removes the hidden bits. Reveal fails. |

The window asks before a JPG save, because that file cannot be revealed later.

## Run the program

Python 3.11 or later is required.

```bat
py -m pip install -r requirements.txt
py -m stegovault
```

On this PC you can also double-click `run.bat`, or the StegoVault shortcut on the desktop.

The command line uses the same two actions:

```bat
py -m stegovault hide --cover samples\harbour-photo.jpg --output hidden.png --message "The tutorial is moved to Friday." --password "BlueHarbour-Test-2026" --format png
py -m stegovault reveal --image hidden.png --password "BlueHarbour-Test-2026"
```

`--format` may be `png`, `webp`, or `jpg`.

## Final validation

Use the sample picture, or `samples\harbour-photo.jpg`. Use this message and these passwords for every case:

- Message: `The tutorial is moved to Friday.`
- Right password: `BlueHarbour-Test-2026`
- Wrong password: `BlueHarbour-Test-2025`

A case passes only when what happens matches the expected result.

| ID | What to do | Expected result |
| --- | --- | --- |
| T1 | Hide the message and look at the new picture beside the original. | The new picture still looks like the original. |
| T2 | Search the new file for the sentence. | The sentence is not stored as plain text. |
| T3 | Reveal with the wrong password. | No message. The program reports failure. |
| T4 | Reveal with the right password. | The exact sentence is shown. |
| T5 | Reveal a second time with the right password. | The same sentence is shown again. |
| T6 | Flip the last bit of the top-left red value, then Reveal with the right password. | No message. The program reports failure. |
| T7 | Save the protected picture as JPG at quality 90, save that back to PNG, then Reveal. | No message. The program reports failure. |
| T8 | Resize the protected picture, then Reveal. | No message. The program reports failure. |
| T9 | Save the protected PNG again without changing the pixels, then Reveal with the right password. | The exact sentence is shown. |
| T10 | Compare each colour of the protected picture with the original. | No colour differs by more than 1. |
| T11 | On an 800 by 600 picture, try to hide 200,000 characters. | Hide stops, explains that the picture is too small, and writes no file. |
| T12 | Hide with an empty password, then with an empty message. | Both are refused, and the program says what is missing. |
| T13 | Compare the original file before and after Hide. | The original file is unchanged. The result is a separate file. |

The cases to explain in the viva are T3, T4, and T6: a wrong password, the right password, and a changed picture.

Run the same checks automatically:

```bat
py -m unittest discover -s tests -v
```

`tests/test_crypto.py` checks the cipher with no picture: the key size, a matching password, a wrong password, a flipped ciphertext bit, a changed header, and a cut-short package.

`tests/test_stegovault.py` checks T1 to T13, plus a WEBP save that still reveals the message and a JPG save that does not.

## What the file does not show

`strings` does not show the sentence, the password, or the word `STGV`, because those bits are spread across the pixels and the sentence is encrypted first. `steghide` does not read this file, because StegoVault does not use the steghide format. A program that reads the last colour bits can rebuild the sealed package. It still cannot show the sentence without the password.
