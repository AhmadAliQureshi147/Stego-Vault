# StegoVault

StegoVault hides one private message inside a normal picture. You type the message and a password. The program locks the message, then tucks that locked message into the picture. The new picture still looks like the original. The password is not stored in the file, in the picture, or in the program. Someone who has the picture but not the password cannot read the message.

Encryption scrambles the sentence. Steganography hides the fact that a sentence is there. StegoVault does both.

## A simple example

Message: `Meet me at the library at 4.`
Password: `BlueHarbour-Test-2026`
Picture: `holiday.png`

1. Choose **Hide**, open `holiday.png`, and type the message and password. The original file is not changed.
2. Choose PNG, WEBP, or JPG, then press **Hide message**.
3. Save the new file. The suggested name is `holiday-encrypted-with-stegovault.png`. You can change it.

The new picture looks like the holiday photo. Searching the file for "library" finds nothing. **Reveal**, the new picture, and the same password return the exact sentence. A wrong password shows one failure sentence and no message.

Each Hide also picks a fresh **salt** (16 random bytes) and a fresh **nonce** (12 random bytes). They are not the password. They are stored in the hidden package so Reveal can rebuild the same lock. A new salt means the same password does not make the same key twice. A new nonce means the same sentence does not come out as the same bytes twice.

## The algorithms, one piece at a time

Two jobs happen, in this order. First the password is turned into a metal key. Then that key locks the sentence. The full names are **PBKDF2-HMAC-SHA256** (the key) and **AES-256-GCM** (the lock).

**What a hash is.** A hash is a fingerprint of whatever you put in. Put in the word `cat` and you always get the same fingerprint. Put in `cat ` with a space and you get a different fingerprint. You cannot look at the fingerprint and rebuild the word, just as you cannot turn a smoothie back into the banana and the milk. SHA-256 is the fingerprint recipe StegoVault uses.

**HMAC.** This stirs two things in one bowl so you cannot unstir them. The two things are your password and the salt. The stir uses the SHA-256 fingerprint.

**PBKDF2.** This is the recipe that turns the password into the metal key. The lock does not take the letters `c-a-t`. It takes the key this recipe made. The same password and the same salt always make the same key. A different salt makes a different key.

**Rounds.** One stir of that bowl is one round. StegoVault stirs **600,000** times. One stir would be instant, so a guessing machine could try millions of passwords. Six hundred thousand stirs make every guess slow. The pause you see is this stirring, not the picture being drawn. Reveal stirs the same 600,000 times with the salt saved in the picture, and gets the same key.

**AES.** This is the lockbox. The sentence goes in. Scrambled paper comes out. That scrambled paper is the ciphertext.

**256.** This is how many different keys the lock can have. A bike lock with 1 dial has 10 choices. A lock with 2 dials has 100. This lock is in a much larger league: the key is 256 bits long, which is 32 bytes. Guessing it by trying every key is not practical.

**GCM.** This puts a wax seal on the locked box, as well as locking it. On Reveal the program looks at the seal before it shows any sentence. A wrong password makes the wrong key, so the seal does not match. If someone changes even a tiny part of the locked box, the seal does not match either. Both times you see the same sentence, and the program does not say which problem it was:

> The message could not be revealed. The password is wrong or the image was modified.

The picture stores the locked box, the salt, the nonce, and the wax seal. It does not store the password or the key.

## How the picture hides the message

Think of the picture as a poster on a wall. The locked note is written on that poster so lightly that, from a normal distance, the poster looks unchanged.

**PNG and WEBP** use a pencil mark so faint that the eye skips it. The note is written from the top-left, across each row. If someone rubs out even one of those marks, Reveal refuses to open the message. That is how the program notices the poster was touched.

**JPG** is different. Saving a JPG is like photocopying the poster. A faint pencil mark disappears on the copy. So for JPG the program writes the note a little more firmly, and writes each part several times. A later photocopy still agrees on what was written. Shrinking or cropping the poster moves those marks out of line, and the message is lost. A PNG that you later turn into a JPG also loses the message, because that file used the faint pencil, not the stronger JPG writing.

The thin bar under the message only answers “how much of this poster will the note use?” It is not a loading bar, and it does not look for an old note already in the picture. A JPG fills up sooner, because the note is written several times so a photocopy can still be read.

## Run it

Unzip the folder. Do not start it from inside the zip window. The first run needs the internet.

- **Windows:** double-click `run.bat`. If Python 3.11 or newer is missing, the file installs Python 3.12, then the libraries, then opens the window.
- **Linux:** `chmod +x run.sh` and `./run.sh`. Python 3.11 or newer must already be installed. The script creates `.venv` and installs the libraries. If Tk is missing, it prints the install command.

```bash
./run.sh hide --cover cover.png --output hidden.png --message "The tutorial is moved to Friday." --password "BlueHarbour-Test-2026" --format png
./run.sh reveal --image hidden.png --password "BlueHarbour-Test-2026"
```

`--format` may be `png`, `webp`, or `jpg`. On Windows, `run.bat` accepts the same words after the file name.

## Files

| File | Job |
| --- | --- |
| `stegovault/gui.py` | The window |
| `stegovault/cli.py` | The same actions from the command line |
| `stegovault/engine.py` | Opens the picture, calls the lock, saves a new file |
| `stegovault/crypto.py` | Password to key, then AES-256-GCM |
| `stegovault/stego.py` | Hides the package in the last colour bit |
| `stegovault/jpegstego.py` | Hides the package in a JPG block pattern |
| `run.bat`, `run.sh` | First-run setup, then the window |

Hide writes nothing if the password or message is empty, the file is not a picture, the new name is the original name, the picture is too small, the format is not PNG, WEBP, or JPG, or the folder cannot be written.

## Checks

Use any picture. The sample button creates `samples/harbour.png` if you need one.

- Message: `The tutorial is moved to Friday.`
- Right password: `BlueHarbour-Test-2026`
- Wrong password: `BlueHarbour-Test-2025`

| ID | What to do | Expected result |
| --- | --- | --- |
| T1 | Hide, and compare the pictures. | The new one still looks like the original. |
| T2 | Search the new file for the sentence. | It is not stored as plain text. |
| T3 | Reveal with the wrong password. | Failure, and no message. |
| T4 | Reveal with the right password. | The exact sentence. |
| T5 | Reveal again with the right password. | The same sentence. |
| T6 | Flip one hidden bit in the PNG, then Reveal. | Failure. |
| T7 | Save that PNG as JPG, then back to PNG, then Reveal. | Failure. A JPG made by Hide still works. |
| T8 | Resize the picture, then Reveal. | Failure. |
| T9 | Save the PNG again without changing pixels, then Reveal. | The exact sentence. |
| T10 | Compare colours with the original. | No colour changes by more than 1. |
| T11 | Hide 200,000 characters in an 800×600 picture. | No file is written. |
| T12 | Hide with an empty password, then an empty message. | Both are refused. |
| T13 | Compare the original file before and after Hide. | The original is unchanged. |

The viva cases are T3, T4, and T6. Run them all with:

```bash
python -m unittest discover -s tests -v
```

`tests/test_crypto.py` checks the lock with no picture. `tests/test_stegovault.py` checks T1–T13, WEBP, and a JPG that still reveals after another save.

Steghide cannot read these files. StegoVault does not use that format. Someone who can read the last colour bits of a PNG can rebuild the locked package. They still cannot read the sentence without the password.
