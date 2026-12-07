"""Desktop window for hiding and revealing one short message."""

from __future__ import annotations

import os
import tempfile
import threading
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image, ImageDraw

from stegovault.engine import (
    HEADER_LEN,
    TAG_LEN,
    HideError,
    RevealError,
    capacity_bits,
    hide,
    make_sample_picture,
    reveal,
)

BG = "#0b1220"
PANEL = "#121a2b"
CARD = "#1a2740"
LINE = "#2c4060"
TEXT = "#e8eef8"
MUTED = "#93a4bd"
ACCENT = "#3ee0b0"
ACCENT_DIM = "#12382e"
WARN = "#f0b429"
DANGER = "#ff6b6b"
DANGER_DIM = "#3a1c24"
OK_DIM = "#12382e"

IMAGE_TYPES = [
    ("Pictures", "*.png *.jpg *.jpeg *.webp"),
    ("All files", "*.*"),
]


class StegoVaultApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("StegoVault")
        self.configure(fg_color=BG)
        self.minsize(1040, 700)
        self._center(1180, 760)
        self._set_icon()

        self.cover_path: Path | None = None
        self.cover_image: Image.Image | None = None
        self.output_path: Path | None = None
        self.mode = "Hide"
        self.busy = False
        self._photo: ctk.CTkImage | None = None
        self._draft = ""

        self._build()
        self._enable_drop()
        self.bind("<Control-o>", lambda _event: self._browse())
        self.bind("<Control-Return>", lambda _event: self._run())
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def _center(self, width: int, height: int) -> None:
        self.update_idletasks()
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _set_icon(self) -> None:
        try:
            mark = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            draw = ImageDraw.Draw(mark)
            draw.rounded_rectangle((2, 2, 62, 62), radius=14, fill=(18, 32, 52, 255))
            draw.rounded_rectangle((22, 28, 42, 50), radius=4, outline=(62, 224, 176, 255), width=3)
            draw.arc((24, 16, 40, 34), 200, 340, fill=(62, 224, 176, 255), width=3)
            icon_path = Path(tempfile.gettempdir()) / "stegovault.ico"
            mark.save(icon_path, format="ICO", sizes=[(64, 64)])
            self.iconbitmap(str(icon_path))
        except Exception:
            pass

    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(18, 8))
        ctk.CTkLabel(
            header, text="StegoVault", text_color=TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=28, weight="bold"),
        ).pack(side="left")
        ctk.CTkLabel(
            header, text="A password-protected message, hidden in a picture",
            text_color=MUTED, font=ctk.CTkFont(family="Segoe UI", size=14),
        ).pack(side="left", padx=(14, 0), pady=(8, 0))

        body = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        body.grid(row=1, column=0, sticky="nsew", padx=22, pady=(0, 8))
        body.grid_columnconfigure(0, weight=6)
        body.grid_columnconfigure(1, weight=5)
        body.grid_rowconfigure(0, weight=1)

        self._build_preview(body)
        self._build_controls(body)
        self._build_status()

    def _build_preview(self, parent) -> None:
        card = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=18, border_width=1, border_color=LINE)
        card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        card.grid_rowconfigure(1, weight=1)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card, text="Picture", text_color=TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 8))

        self.stage = ctk.CTkFrame(card, fg_color=CARD, corner_radius=14, border_width=1, border_color=LINE)
        self.stage.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 8))
        self.stage.grid_rowconfigure(0, weight=1)
        self.stage.grid_columnconfigure(0, weight=1)
        self.stage.bind("<Button-1>", lambda _event: self._browse())

        self.preview = ctk.CTkLabel(
            self.stage,
            text="Drop a picture here\nor click to browse",
            text_color=MUTED,
            font=ctk.CTkFont(family="Segoe UI", size=16),
            fg_color="transparent",
        )
        self.preview.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)
        self.preview.bind("<Button-1>", lambda _event: self._browse())

        self.meta = ctk.CTkLabel(
            card, text="PNG and WEBP keep the hidden bits. JPG compression removes them.",
            text_color=MUTED, font=ctk.CTkFont(family="Segoe UI", size=12), anchor="w",
        )
        self.meta.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))

        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 16))
        ctk.CTkButton(
            actions, text="Browse", width=110, height=36, corner_radius=10,
            fg_color=ACCENT, hover_color="#2cb890", text_color="#06281e",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            command=self._browse,
        ).pack(side="left")
        ctk.CTkButton(
            actions, text="Use a sample picture", width=170, height=36, corner_radius=10,
            fg_color=CARD, hover_color=LINE, border_width=1, border_color=LINE, text_color=TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=13),
            command=self._use_sample,
        ).pack(side="left", padx=(8, 0))
        self.folder_button = ctk.CTkButton(
            actions, text="Show saved file", width=140, height=36, corner_radius=10,
            fg_color=CARD, hover_color=LINE, border_width=1, border_color=LINE, text_color=TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=13),
            command=self._show_saved, state="disabled",
        )
        self.folder_button.pack(side="right")

    def _build_controls(self, parent) -> None:
        card = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=18, border_width=1, border_color=LINE)
        card.grid(row=0, column=1, sticky="nsew")
        card.grid_columnconfigure(0, weight=1)

        self.mode_switch = ctk.CTkSegmentedButton(
            card, values=["Hide", "Reveal"], height=36,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color=PANEL, background_corner_colors=(PANEL, PANEL, PANEL, PANEL),
            selected_color=ACCENT, selected_hover_color="#2cb890",
            unselected_color=CARD, unselected_hover_color=LINE,
            text_color=TEXT, command=self._on_mode,
        )
        self.mode_switch.grid(row=0, column=0, sticky="ew", padx=18, pady=(18, 12))
        self.mode_switch.set("Hide")

        ctk.CTkLabel(
            card, text="Message", text_color=TEXT, anchor="w",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        ).grid(row=1, column=0, sticky="ew", padx=18)
        self.message = ctk.CTkTextbox(
            card, height=130, corner_radius=12, fg_color=CARD, border_width=1, border_color=LINE,
            text_color=TEXT, font=ctk.CTkFont(family="Segoe UI", size=14), wrap="word",
        )
        self.message.grid(row=2, column=0, sticky="ew", padx=18, pady=(6, 12))
        self.message.bind("<KeyRelease>", lambda _event: self._update_capacity())

        ctk.CTkLabel(
            card, text="Password", text_color=TEXT, anchor="w",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        ).grid(row=3, column=0, sticky="ew", padx=18)
        password_row = ctk.CTkFrame(card, fg_color="transparent")
        password_row.grid(row=4, column=0, sticky="ew", padx=18, pady=(6, 4))
        password_row.grid_columnconfigure(0, weight=1)
        self.password = ctk.CTkEntry(
            password_row, show="•", height=40, corner_radius=10,
            fg_color=CARD, border_color=LINE, text_color=TEXT,
            placeholder_text="Type the password",
            font=ctk.CTkFont(family="Segoe UI", size=14),
        )
        self.password.grid(row=0, column=0, sticky="ew")
        self.password.bind("<Return>", lambda _event: self._run())
        self.eye = ctk.CTkButton(
            password_row, text="Show", width=72, height=40, corner_radius=10,
            fg_color=CARD, hover_color=LINE, border_width=1, border_color=LINE, text_color=TEXT,
            command=self._toggle_password,
        )
        self.eye.grid(row=0, column=1, padx=(8, 0))
        ctk.CTkLabel(
            card, text="The password is used for this action and is not stored.",
            text_color=MUTED, anchor="w", font=ctk.CTkFont(family="Segoe UI", size=12),
        ).grid(row=5, column=0, sticky="ew", padx=18, pady=(0, 10))

        self.format_label = ctk.CTkLabel(
            card, text="Save the new picture as", text_color=TEXT, anchor="w",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        )
        self.format_label.grid(row=6, column=0, sticky="ew", padx=18)
        self.format_row = ctk.CTkFrame(card, fg_color=CARD, corner_radius=10)
        self.format_row.grid(row=7, column=0, sticky="ew", padx=18, pady=(6, 4))
        self.format_row.grid_columnconfigure((0, 1, 2), weight=1)
        self.format_value = "PNG"
        self.format_buttons = {}
        for column, name in enumerate(("PNG", "WEBP", "JPG")):
            button = ctk.CTkButton(
                self.format_row, text=name, height=34, corner_radius=8,
                fg_color=CARD, hover_color=LINE, text_color=TEXT,
                font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
                command=lambda chosen=name: self._set_format(chosen),
            )
            button.grid(row=0, column=column, sticky="ew", padx=3, pady=3)
            self.format_buttons[name] = button
        self.jpg_note = ctk.CTkLabel(
            card, text="JPG squeezes the picture and wipes the hidden bits. Reveal will fail.",
            text_color=WARN, anchor="w", font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.jpg_note.grid(row=8, column=0, sticky="ew", padx=18, pady=(0, 8))
        self.jpg_note.grid_remove()
        self._set_format("PNG")

        self.capacity_label = ctk.CTkLabel(
            card, text="Choose a picture to see how much can be hidden.",
            text_color=MUTED, anchor="w", font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.capacity_label.grid(row=9, column=0, sticky="ew", padx=18, pady=(4, 4))
        self.capacity = ctk.CTkProgressBar(card, height=8, corner_radius=3, progress_color=ACCENT, fg_color=LINE)
        self.capacity.grid(row=10, column=0, sticky="ew", padx=18, pady=(0, 14))
        self.capacity.set(0)

        self.action = ctk.CTkButton(
            card, text="Hide message", height=46, corner_radius=12,
            fg_color=ACCENT, hover_color="#2cb890", text_color="#06281e",
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
            command=self._run,
        )
        self.action.grid(row=11, column=0, sticky="ew", padx=18, pady=(4, 8))
        ctk.CTkButton(
            card, text="Copy message", height=34, corner_radius=10,
            fg_color="transparent", hover_color=CARD, text_color=MUTED,
            font=ctk.CTkFont(family="Segoe UI", size=13),
            command=self._copy_message,
        ).grid(row=12, column=0, sticky="e", padx=18, pady=(0, 16))

    def _build_status(self) -> None:
        self.status = ctk.CTkLabel(
            self, text="Ready. Choose a picture, type a message and a password, then hide it.",
            fg_color=PANEL, text_color=TEXT, anchor="w", corner_radius=12, height=42,
            font=ctk.CTkFont(family="Segoe UI", size=13),
        )
        self.status.grid(row=2, column=0, sticky="ew", padx=22, pady=(0, 16))

    def _enable_drop(self) -> None:
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD
        except Exception:
            return
        try:
            TkinterDnD._require(self)
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._on_drop)
            self.stage.drop_target_register(DND_FILES)
            self.stage.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:
            pass

    def _on_drop(self, event) -> None:
        paths = _split_drop(event.data)
        if paths:
            self._load_cover(Path(paths[0]))

    def _on_mode(self, value: str) -> None:
        if value == self.mode or self.busy:
            self.mode_switch.set(self.mode)
            return
        if value == "Reveal":
            self._draft = self.message.get("1.0", "end-1c")
            self.message.delete("1.0", "end")
        else:
            self.message.delete("1.0", "end")
            self.message.insert("1.0", self._draft)
        self.mode = value
        revealing = value == "Reveal"
        if revealing:
            self.format_label.grid_remove()
            self.format_row.grid_remove()
            self.jpg_note.grid_remove()
            self.capacity_label.grid_remove()
            self.capacity.grid_remove()
            self.action.configure(text="Reveal message")
            self._set_status("Choose the picture that carries the message, then type its password.", PANEL, TEXT)
        else:
            self.format_label.grid()
            self.format_row.grid()
            self.capacity_label.grid()
            self.capacity.grid()
            self._on_format(self.format_value)
            self.action.configure(text="Hide message")
            self._update_capacity()
            self._set_status("Ready. Choose a picture, type a message and a password, then hide it.", PANEL, TEXT)

    def _set_format(self, value: str) -> None:
        self.format_value = value
        for name, button in self.format_buttons.items():
            if name == value:
                button.configure(fg_color="#245046", hover_color="#2d6558")
            else:
                button.configure(fg_color=CARD, hover_color=LINE)
        self._on_format(value)

    def _on_format(self, value: str) -> None:
        if value == "JPG":
            self.jpg_note.grid()
        else:
            self.jpg_note.grid_remove()

    def _toggle_password(self) -> None:
        if self.password.cget("show") == "":
            self.password.configure(show="•")
            self.eye.configure(text="Show")
        else:
            self.password.configure(show="")
            self.eye.configure(text="Hide")

    def _browse(self) -> None:
        if self.busy:
            return
        selected = filedialog.askopenfilename(title="Choose a picture", filetypes=IMAGE_TYPES)
        if selected:
            self._load_cover(Path(selected))

    def _use_sample(self) -> None:
        if self.busy:
            return
        destination = Path(__file__).resolve().parent.parent / "samples" / "harbour.png"
        self._set_status("Creating a sample picture…", PANEL, TEXT)
        self.update_idletasks()
        make_sample_picture(destination, 960, 640)
        self._load_cover(destination)

    def _load_cover(self, path: Path) -> None:
        try:
            with Image.open(path) as source:
                source.load()
                image = source.convert("RGBA") if "A" in source.getbands() else source.convert("RGB")
                image.load()
        except Exception:
            self._set_status("That file could not be opened as a picture.", DANGER_DIM, DANGER)
            return
        self.cover_path = path
        self.cover_image = image
        self.output_path = None
        self.folder_button.configure(state="disabled")
        self._show_image(image.convert("RGB"), f"{path.name}   ·   {image.width} × {image.height}")
        self._update_capacity()
        if self.mode == "Hide":
            self._set_status(f"Loaded {path.name}. The original file will not be changed.", PANEL, TEXT)

    def _show_image(self, image: Image.Image, caption: str) -> None:
        fitted = _fit(image, 560, 430)
        self._photo = ctk.CTkImage(light_image=fitted, dark_image=fitted, size=fitted.size)
        self.preview.configure(image=self._photo, text="")
        self.meta.configure(text=caption)

    def _show_pair(self, original: Image.Image, protected: Image.Image, caption: str) -> None:
        pair = _pair(original.convert("RGB"), protected.convert("RGB"), 560, 430)
        self._photo = ctk.CTkImage(light_image=pair, dark_image=pair, size=pair.size)
        self.preview.configure(image=self._photo, text="")
        self.meta.configure(text=caption)

    def _update_capacity(self) -> None:
        if self.mode != "Hide":
            return
        if self.cover_image is None:
            self.capacity.set(0)
            self.capacity.configure(progress_color=ACCENT)
            self.capacity_label.configure(text="Choose a picture to see how much can be hidden.", text_color=MUTED)
            return
        available = capacity_bits(self.cover_image.width, self.cover_image.height)
        message = self.message.get("1.0", "end-1c")
        needed = (HEADER_LEN + len(message.encode("utf-8")) + TAG_LEN) * 8
        fraction = 0 if available == 0 else min(1, needed / available)
        self.capacity.set(fraction)
        if needed > available:
            self.capacity.configure(progress_color=DANGER)
            self.capacity_label.configure(
                text=f"Too small. This message needs {needed:,} bits and the picture holds {available:,}.",
                text_color=DANGER,
            )
        else:
            self.capacity.configure(progress_color=ACCENT)
            percent = 0 if available == 0 else (100 * needed / available)
            if needed > 0 and percent < 0.1:
                percent_text = f"{percent:.2f}"
            else:
                percent_text = f"{percent:.1f}"
            self.capacity_label.configure(
                text=f"{needed:,} of {available:,} bits  ·  {percent_text}% of the picture",
                text_color=MUTED,
            )

    def _run(self) -> None:
        if self.busy:
            return
        if self.mode == "Hide":
            self._start_hide()
        else:
            self._start_reveal()

    def _start_hide(self) -> None:
        if self.cover_path is None:
            self._set_status("Choose a picture first.", DANGER_DIM, DANGER)
            return
        message = self.message.get("1.0", "end-1c")
        password = self.password.get()
        if password == "":
            self._set_status("A password is required.", DANGER_DIM, DANGER)
            return
        if message == "":
            self._set_status("A message is required.", DANGER_DIM, DANGER)
            return
        image_format = self.format_value.lower()
        if image_format == "jpg":
            keep_png = messagebox.askyesno(
                "JPG will not keep the message",
                "JPEG compression removes the hidden bits, so Reveal on a JPG will fail.\n\nSave as PNG instead?",
            )
            if keep_png:
                image_format = "png"
                self._set_format("PNG")
        suffix = {"png": ".png", "webp": ".webp", "jpg": ".jpg"}[image_format]
        suggested = self.cover_path.with_name(f"{self.cover_path.stem}-stegovault{suffix}")
        selected = filedialog.asksaveasfilename(
            title="Save the new picture",
            initialfile=suggested.name,
            defaultextension=suffix,
            filetypes=[("Picture", f"*{suffix}")],
        )
        if not selected:
            return
        output = Path(selected).with_suffix(suffix)
        if output.resolve() == self.cover_path.resolve():
            self._set_status("Choose a new file name. The original picture is left unchanged.", DANGER_DIM, DANGER)
            return
        self._set_busy(True, "Encrypting the message and hiding it in the picture…")
        cover = self.cover_path
        worker = threading.Thread(
            target=self._hide_worker,
            args=(cover, output, message, password, image_format),
            daemon=True,
        )
        worker.start()

    def _hide_worker(self, cover, output, message, password, image_format) -> None:
        try:
            report = hide(cover, output, message, password, image_format)
        except (HideError, OSError) as exc:
            text = str(exc)
            self.after(0, lambda: self._finish_error(text))
            return
        self.after(0, lambda: self._finish_hide(report))

    def _finish_hide(self, report) -> None:
        self.output_path = report.output_path
        self.folder_button.configure(state="normal")
        try:
            with Image.open(report.output_path) as saved:
                saved.load()
                protected = saved.convert("RGB")
        except Exception:
            protected = None
        if self.cover_image is not None and protected is not None:
            self._show_pair(
                self.cover_image,
                protected,
                f"Original and protected  ·  largest colour change {report.max_channel_change}",
            )
        if report.lossy:
            self._set_status(
                "Saved as JPG. Compression removed the hidden bits, so Reveal on this file will fail.",
                "#3a3014",
                WARN,
            )
        else:
            self._set_status(
                f"Hidden in {report.output_path.name}. The original file was not changed.",
                OK_DIM,
                ACCENT,
            )
        self._set_busy(False)

    def _start_reveal(self) -> None:
        if self.cover_path is None:
            self._set_status("Choose the picture that carries the message.", DANGER_DIM, DANGER)
            return
        password = self.password.get()
        if password == "":
            self._set_status("A password is required.", DANGER_DIM, DANGER)
            return
        self._set_busy(True, "Checking the password and reading the hidden message…")
        image = self.cover_path
        worker = threading.Thread(target=self._reveal_worker, args=(image, password), daemon=True)
        worker.start()

    def _reveal_worker(self, image, password) -> None:
        try:
            message = reveal(image, password)
        except (HideError, RevealError, OSError) as exc:
            text = str(exc)
            self.after(0, lambda: self._finish_error(text))
            return
        self.after(0, lambda: self._finish_reveal(message))

    def _finish_reveal(self, message: str) -> None:
        self.message.delete("1.0", "end")
        self.message.insert("1.0", message)
        self._set_status("The message was revealed. It is shown above.", OK_DIM, ACCENT)
        self._set_busy(False)

    def _finish_error(self, text: str) -> None:
        self._set_status(text, DANGER_DIM, DANGER)
        self._set_busy(False)

    def _set_busy(self, busy: bool, text: str | None = None) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.action.configure(state=state, text="Working…" if busy else ("Reveal message" if self.mode == "Reveal" else "Hide message"))
        self.mode_switch.configure(state=state)
        if text:
            self._set_status(text, "#14283a", "#8ec8ff")

    def _set_status(self, text: str, background: str, colour: str) -> None:
        self.status.configure(text="  " + text, fg_color=background, text_color=colour)

    def _copy_message(self) -> None:
        text = self.message.get("1.0", "end-1c")
        if text == "":
            self._set_status("There is no message to copy.", PANEL, TEXT)
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self._set_status("Message copied.", OK_DIM, ACCENT)

    def _show_saved(self) -> None:
        if self.output_path is None or not self.output_path.exists():
            return
        os.startfile(self.output_path.parent)


def _fit(image: Image.Image, max_width: int, max_height: int) -> Image.Image:
    copy = image.copy()
    copy.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)
    return copy


def _pair(original: Image.Image, protected: Image.Image, max_width: int, max_height: int) -> Image.Image:
    gap = 18
    slot_w = (max_width - gap) // 2
    slot_h = max_height - 28
    left = _fit(original, slot_w, slot_h)
    right = _fit(protected, slot_w, slot_h)
    canvas = Image.new("RGB", (max_width, max_height), (26, 39, 64))
    canvas.paste(left, ((slot_w - left.width) // 2, 28 + (slot_h - left.height) // 2))
    canvas.paste(right, (slot_w + gap + (slot_w - right.width) // 2, 28 + (slot_h - right.height) // 2))
    draw = ImageDraw.Draw(canvas)
    draw.text((12, 6), "Original", fill=(147, 164, 189))
    draw.text((slot_w + gap + 12, 6), "Protected", fill=(62, 224, 176))
    return canvas


def _split_drop(data: str) -> list[str]:
    paths: list[str] = []
    token = ""
    braced = False
    for char in data:
        if char == "{":
            braced = True
            token = ""
        elif char == "}":
            braced = False
            paths.append(token)
            token = ""
        elif char == " " and not braced:
            if token:
                paths.append(token)
                token = ""
        else:
            token += char
    if token:
        paths.append(token)
    return paths


def run_app() -> None:
    app = StegoVaultApp()
    app.mainloop()
