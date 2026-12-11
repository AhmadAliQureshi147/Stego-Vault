"""Desktop window for hiding and revealing one short message."""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import threading
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog


def _prepare_widget_fonts() -> None:
    """Install the widget font before the window is created.

    Without it, buttons and the progress bar are drawn from little circles.
    """
    spec = importlib.util.find_spec("customtkinter")
    if spec is None or spec.origin is None:
        return
    package = Path(spec.origin).parent
    fonts = [
        package / "assets" / "fonts" / "Roboto" / "Roboto-Regular.ttf",
        package / "assets" / "fonts" / "Roboto" / "Roboto-Medium.ttf",
        package / "assets" / "fonts" / "CustomTkinter_shapes_font.otf",
    ]
    folders = [Path.home() / ".local" / "share" / "fonts", Path.home() / ".fonts"]
    installed = False
    for folder in folders:
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            continue
        for font in fonts:
            if not font.is_file():
                continue
            target = folder / font.name
            try:
                if not target.is_file() or target.stat().st_size != font.stat().st_size:
                    shutil.copy(font, target)
                    installed = True
            except OSError:
                continue
    if installed:
        subprocess.run(
            ["fc-cache", "-f", str(folders[0]), str(folders[1])],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


_prepare_widget_fonts()

import customtkinter as ctk
from customtkinter.windows.widgets.core_rendering.draw_engine import DrawEngine
from PIL import Image, ImageDraw, ImageFont, ImageTk

if DrawEngine.preferred_drawing_method == "circle_shapes":
    DrawEngine.preferred_drawing_method = "polygon_shapes"

FONT = "DejaVu Sans"

from stegovault.engine import (
    HEADER_LEN,
    TAG_LEN,
    HideError,
    RevealError,
    capacity_bits,
    hide,
    jpeg_capacity_bits,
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
DANGER = "#ff6b6b"
DANGER_DIM = "#3a1c24"
OK_DIM = "#12382e"

IMAGE_TYPES = [
    ("Pictures", "*.png *.jpg *.jpeg *.webp"),
    ("All files", "*.*"),
]


def _discard_output(path: Path) -> None:
    """Remove a picture that finished after Stop or after the window closed."""
    for candidate in (path, Path(str(path) + ".writing")):
        try:
            candidate.unlink()
        except OSError:
            pass


def _open_logo(name: str) -> Image.Image:
    return Image.open(Path(__file__).with_name(name)).convert("RGBA")


class StegoVaultApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("StegoVault")
        self.configure(fg_color=BG)
        self.minsize(880, 520)
        self._center(1180, 760)
        self._choose_font()
        self._mark = _open_logo("logo-mark.png")
        self._wordmark = _open_logo("logo-word.png")
        self._full_logo = _open_logo("logo-full.png")
        self._set_icon()

        self.cover_path: Path | None = None
        self.cover_image: Image.Image | None = None
        self.cover_size: tuple[int, int] | None = None
        self.output_path: Path | None = None
        self.mode = "Hide"
        self.busy = False
        self._job_id = 0
        self._clear_after = None
        self._photo: ctk.CTkImage | None = None
        self._draft = ""
        self._load_id = 0
        self._stage_size = (0, 0)
        self._status_wrap = 0
        self._preview_token = None
        self._pair_images = None
        self._caption = ""

        self._build()
        self._enable_drop()
        self.bind("<Control-o>", lambda _event: self._browse())
        self.bind("<Control-Return>", lambda _event: self._run())
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _center(self, width: int, height: int) -> None:
        self.update_idletasks()
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _choose_font(self) -> None:
        global FONT
        try:
            families = set(tkfont.families(self))
        except Exception:
            return
        for name in ("DejaVu Sans", "Ubuntu", "Noto Sans", "Liberation Sans", "Segoe UI"):
            if name in families:
                FONT = name
                return

    def _set_icon(self) -> None:
        try:
            from PIL import ImageTk

            icon = self._mark.resize((128, 128), Image.Resampling.LANCZOS)
            self._icon_photo = ImageTk.PhotoImage(icon)
            self.iconphoto(True, self._icon_photo)
        except Exception:
            pass

    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(16, 6))
        self._header_logo = ctk.CTkImage(light_image=self._mark, dark_image=self._mark, size=(86, 60))
        ctk.CTkLabel(header, image=self._header_logo, text="").pack(side="left")
        titles = ctk.CTkFrame(header, fg_color="transparent")
        titles.pack(side="left", padx=(12, 0))
        self._header_word = ctk.CTkImage(light_image=self._wordmark, dark_image=self._wordmark, size=(248, 40))
        ctk.CTkLabel(titles, image=self._header_word, text="").pack(anchor="w")
        ctk.CTkLabel(
            titles, text="A password-protected message, hidden in a picture",
            text_color=MUTED, anchor="w", font=ctk.CTkFont(family=FONT, size=13),
        ).pack(anchor="w", pady=(2, 0))

        body = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        body.grid(row=1, column=0, sticky="nsew", padx=22, pady=(0, 8))
        # The same ratio for every picture. A wide or tall file cannot push either side.
        body.grid_columnconfigure(0, weight=6, uniform="split")
        body.grid_columnconfigure(1, weight=5, uniform="split")
        body.grid_rowconfigure(0, weight=1)

        self._build_preview(body)
        self._build_controls(body)
        self._build_status()

    def _build_preview(self, parent) -> None:
        card = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=18, border_width=1, border_color=LINE)
        card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        card.grid_propagate(False)
        card.grid_rowconfigure(1, weight=1)
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(2, minsize=36)

        ctk.CTkLabel(
            card, text="Picture", text_color=TEXT,
            font=ctk.CTkFont(family=FONT, size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 8))

        self.stage = ctk.CTkFrame(card, fg_color=CARD, corner_radius=14, border_width=1, border_color="#24584a")
        self.stage.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 8))
        self.stage.grid_rowconfigure(0, weight=1)
        self.stage.grid_columnconfigure(0, weight=1)
        # The picture must not change the size of this box, or a large file moves the window.
        self.stage.grid_propagate(False)
        self.stage.bind("<Configure>", self._on_stage_configure)
        self.stage.bind("<Button-1>", lambda _event: self._browse())

        # A plain label shows the picture at the exact pixel size of this box.
        # CustomTkinter would scale it again and crop a large file.
        self.preview = tk.Label(self.stage, bd=0, highlightthickness=0, bg=CARD, cursor="hand2")
        self.preview.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.preview.bind("<Button-1>", lambda _event: self._browse())
        self.after(80, self._sync_preview)
        self.after(400, self._force_preview)

        self.meta = ctk.CTkLabel(
            card, text="PNG, WEBP, and JPG can all carry the message.",
            text_color=MUTED, font=ctk.CTkFont(family=FONT, size=12), anchor="w",
            justify="left", wraplength=420, height=36,
        )
        self.meta.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
        card.bind("<Configure>", self._fit_meta, add="+")

        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 16))
        ctk.CTkButton(
            actions, text="Browse", width=110, height=36, corner_radius=10,
            fg_color=ACCENT, hover_color="#2cb890", text_color="#06281e",
            font=ctk.CTkFont(family=FONT, size=13, weight="bold"),
            command=self._browse,
        ).pack(side="left")
        ctk.CTkButton(
            actions, text="Use a sample picture", width=170, height=36, corner_radius=10,
            fg_color=CARD, hover_color=LINE, border_width=1, border_color=LINE, text_color=TEXT,
            font=ctk.CTkFont(family=FONT, size=13),
            command=self._use_sample,
        ).pack(side="left", padx=(8, 0))
        self.folder_button = ctk.CTkButton(
            actions, text="Show saved file", width=140, height=36, corner_radius=10,
            fg_color=CARD, hover_color=LINE, border_width=1, border_color=LINE, text_color=TEXT,
            font=ctk.CTkFont(family=FONT, size=13),
            command=self._show_saved, state="disabled",
        )
        self.folder_button.pack(side="right")

    def _build_controls(self, parent) -> None:
        card = ctk.CTkScrollableFrame(
            parent, fg_color=PANEL, corner_radius=18, border_width=1, border_color=LINE,
            scrollbar_button_color=LINE, scrollbar_button_hover_color=MUTED,
        )
        card.grid(row=0, column=1, sticky="nsew")
        card.grid_columnconfigure(0, weight=1)

        self.mode_switch = ctk.CTkSegmentedButton(
            card, values=["Hide", "Reveal"], height=36,
            font=ctk.CTkFont(family=FONT, size=13, weight="bold"),
            fg_color=PANEL, background_corner_colors=(PANEL, PANEL, PANEL, PANEL),
            selected_color=ACCENT, selected_hover_color="#2cb890",
            unselected_color=CARD, unselected_hover_color=LINE,
            text_color=TEXT, command=self._on_mode,
        )
        self.mode_switch.grid(row=0, column=0, sticky="ew", padx=18, pady=(18, 12))
        self.mode_switch.set("Hide")

        ctk.CTkLabel(
            card, text="Message", text_color=TEXT, anchor="w",
            font=ctk.CTkFont(family=FONT, size=13, weight="bold"),
        ).grid(row=1, column=0, sticky="ew", padx=18)
        self.message = ctk.CTkTextbox(
            card, height=130, corner_radius=12, fg_color=CARD, border_width=1, border_color=LINE,
            text_color=TEXT, font=ctk.CTkFont(family=FONT, size=14), wrap="word",
        )
        self.message.grid(row=2, column=0, sticky="ew", padx=18, pady=(6, 12))
        self.message.bind("<KeyRelease>", self._on_secret_typed)

        ctk.CTkLabel(
            card, text="Password", text_color=TEXT, anchor="w",
            font=ctk.CTkFont(family=FONT, size=13, weight="bold"),
        ).grid(row=3, column=0, sticky="ew", padx=18)
        password_row = ctk.CTkFrame(card, fg_color="transparent")
        password_row.grid(row=4, column=0, sticky="ew", padx=18, pady=(6, 4))
        password_row.grid_columnconfigure(0, weight=1)
        self.password = ctk.CTkEntry(
            password_row, show="•", height=40, corner_radius=10,
            fg_color=CARD, border_color=LINE, text_color=TEXT,
            placeholder_text="Type the password",
            font=ctk.CTkFont(family=FONT, size=14),
        )
        self.password.grid(row=0, column=0, sticky="ew")
        self.password.bind("<Return>", lambda _event: self._run())
        self.password.bind("<KeyRelease>", lambda _event: self._cancel_clear())
        self.eye = ctk.CTkButton(
            password_row, text="Show", width=72, height=40, corner_radius=10,
            fg_color=CARD, hover_color=LINE, border_width=1, border_color=LINE, text_color=TEXT,
            command=self._toggle_password,
        )
        self.eye.grid(row=0, column=1, padx=(8, 0))
        self.password_note = ctk.CTkLabel(
            card,
            text="The password becomes the AES-256 key. The message is encrypted with that key. The password is not stored.",
            text_color=MUTED, anchor="w", justify="left", wraplength=420, height=52,
            font=ctk.CTkFont(family=FONT, size=12),
        )
        self.password_note.grid(row=5, column=0, sticky="ew", padx=18, pady=(0, 10))
        card.bind("<Configure>", self._fit_controls, add="+")

        self.format_label = ctk.CTkLabel(
            card, text="Save the new picture as", text_color=TEXT, anchor="w",
            font=ctk.CTkFont(family=FONT, size=13, weight="bold"),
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
                font=ctk.CTkFont(family=FONT, size=13, weight="bold"),
                command=lambda chosen=name: self._set_format(chosen),
            )
            button.grid(row=0, column=column, sticky="ew", padx=3, pady=3)
            self.format_buttons[name] = button
        self.jpg_note = ctk.CTkLabel(
            card, text="", height=20,
            text_color=MUTED, anchor="w", font=ctk.CTkFont(family=FONT, size=12),
        )
        self.jpg_note.grid(row=8, column=0, sticky="ew", padx=18, pady=(0, 8))
        self._set_format("PNG")

        self.capacity_label = ctk.CTkLabel(
            card, text="Choose a picture to see how much the message needs.",
            text_color=MUTED, anchor="w", justify="left", wraplength=460, height=40,
            font=ctk.CTkFont(family=FONT, size=12),
        )
        self.capacity_label.grid(row=9, column=0, sticky="ew", padx=18, pady=(4, 4))
        self.capacity = ctk.CTkProgressBar(card, height=8, corner_radius=3, progress_color=ACCENT, fg_color=LINE)
        self.capacity.grid(row=10, column=0, sticky="ew", padx=18, pady=(0, 14))
        self.capacity.set(0)

        action_row = ctk.CTkFrame(card, fg_color="transparent")
        action_row.grid(row=11, column=0, sticky="ew", padx=18, pady=(4, 8))
        action_row.grid_columnconfigure(0, weight=1)
        self.action = ctk.CTkButton(
            action_row, text="Hide message", height=46, corner_radius=12,
            fg_color=ACCENT, hover_color="#2cb890", text_color="#06281e",
            font=ctk.CTkFont(family=FONT, size=16, weight="bold"),
            command=self._run,
        )
        self.action.grid(row=0, column=0, sticky="ew")
        self.stop_button = ctk.CTkButton(
            action_row, text="Stop", width=88, height=46, corner_radius=12,
            fg_color=DANGER_DIM, hover_color="#5a2430", text_color=DANGER,
            font=ctk.CTkFont(family=FONT, size=16, weight="bold"),
            command=self._stop, state="disabled",
        )
        self.stop_button.grid(row=0, column=1, padx=(8, 0))
        ctk.CTkButton(
            card, text="Copy message", height=34, corner_radius=10,
            fg_color="transparent", hover_color=CARD, text_color=MUTED,
            font=ctk.CTkFont(family=FONT, size=13),
            command=self._copy_message,
        ).grid(row=12, column=0, sticky="e", padx=18, pady=(0, 16))

    def _build_status(self) -> None:
        self.status = ctk.CTkLabel(
            self, text="Ready. Choose a picture, type a message and a password, then hide it.",
            fg_color=PANEL, text_color=TEXT, anchor="w", justify="left", corner_radius=14, height=72,
            wraplength=980, font=ctk.CTkFont(family=FONT, size=13),
        )
        self.status.grid(row=2, column=0, sticky="ew", padx=22, pady=(0, 16))
        self.bind("<Configure>", self._fit_status, add="+")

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
        self._cancel_clear()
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
            self.jpg_note.configure(text="")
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
                button.configure(fg_color=ACCENT, hover_color="#2cb890", text_color="#06281e")
            else:
                button.configure(fg_color=CARD, hover_color=LINE, text_color=TEXT)
        self._on_format(value)
        if getattr(self, "capacity", None) is not None:
            self._update_capacity()

    def _on_format(self, value: str) -> None:
        if value == "JPG":
            self.jpg_note.configure(text="JPG keeps the message, including if the file is saved again.")
        else:
            self.jpg_note.configure(text="")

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
        if self.busy:
            return
        self._load_id += 1
        load_id = self._load_id
        self._set_status(f"Opening {path.name}…", PANEL, TEXT)

        def work() -> None:
            try:
                preview, size = _preview_picture(path)
            except Exception:
                self.after(0, lambda: self._cover_failed(load_id))
                return
            self.after(0, lambda: self._apply_cover(load_id, path, preview, size))

        threading.Thread(target=work, daemon=True).start()

    def _cover_failed(self, load_id: int) -> None:
        if load_id != self._load_id or not self.winfo_exists():
            return
        self._set_status("That file could not be opened as a picture.", DANGER_DIM, DANGER)

    def _apply_cover(self, load_id: int, path: Path, preview: Image.Image, size: tuple[int, int]) -> None:
        if load_id != self._load_id or not self.winfo_exists():
            return
        self.cover_path = path
        self.cover_image = preview
        self.cover_size = size
        self.output_path = None
        if self.mode == "Hide":
            self._set_format(_format_of(path))
        self.folder_button.configure(state="disabled")
        self._caption = f"{path.name}   ·   {size[0]} × {size[1]}"
        self._pair_images = None
        self._paint_preview()
        self.after_idle(self._paint_preview)
        self._update_capacity()
        if self.mode == "Hide":
            self._set_status(f"Loaded {path.name}. The original file will not be changed.", PANEL, TEXT)

    def _on_stage_configure(self, event) -> None:
        if event.widget is not self.stage:
            return
        size = (event.width, event.height)
        if size[0] < 40 or size[1] < 40:
            return
        photo = self._photo
        photo_size = (photo.width(), photo.height()) if photo is not None else None
        if size == photo_size:
            self._stage_size = size
            return
        # Ignore a one-pixel twitch. A real resize, or a logo that no longer fits, is redrawn.
        if self._stage_size != (0, 0) and photo_size is not None:
            if abs(size[0] - self._stage_size[0]) < 12 and abs(size[1] - self._stage_size[1]) < 12 and photo_size == self._stage_size:
                return
        self._stage_size = size
        self._preview_token = None
        self._paint_preview()

    def _preview_box(self) -> tuple[int, int] | None:
        width = self.stage.winfo_width()
        height = self.stage.winfo_height()
        if width < 40 or height < 40:
            return None
        return max(1, width), max(1, height)

    def _force_preview(self) -> None:
        if not self.winfo_exists():
            return
        self._preview_token = None
        self._paint_preview()

    def _sync_preview(self, tries: int = 0) -> None:
        """Draw again until the upload box has settled, so the logo is not cut off."""
        if not self.winfo_exists():
            return
        self._preview_token = None
        self._paint_preview()
        if tries < 8:
            self.after(80, lambda: self._sync_preview(tries + 1))

    def _paint_preview(self) -> None:
        box = self._preview_box()
        if box is None:
            return
        pair = getattr(self, "_pair_images", None)
        image = self.cover_image
        if pair is not None:
            picture = _pair(pair[0], pair[1], box[0], box[1])
            caption = self._caption
        elif image is not None:
            picture = _letterbox(image, box[0], box[1])
            caption = getattr(self, "_caption", "")
        else:
            picture = _empty_stage(self._full_logo, box[0], box[1])
            caption = self.meta.cget("text")
        token = (id(image), id(pair) if pair is not None else None, box, caption)
        if token == self._preview_token:
            return
        self._preview_token = token
        self._photo = ImageTk.PhotoImage(picture)
        self.preview.configure(image=self._photo)
        if image is not None or pair is not None:
            self.meta.configure(text=caption)

    def _show_pair(self, original: Image.Image, protected: Image.Image, caption: str) -> None:
        self._pair_images = (original, protected)
        self._caption = caption
        self._preview_token = None
        self._paint_preview()

    def _update_capacity(self) -> None:
        if self.mode != "Hide":
            return
        self.capacity.stop()
        self.capacity._mode = "determinate"
        self.capacity._indeterminate_value = 0
        if self.cover_image is None or self.cover_size is None:
            self.capacity.set(0)
            self.capacity.configure(progress_color=ACCENT)
            self.capacity_label.configure(text="Choose a picture to see how much the message needs.", text_color=MUTED)
            return
        width, height = self.cover_size
        if self.format_value == "JPG":
            available = jpeg_capacity_bits(width, height)
        else:
            available = capacity_bits(width, height)
        message = self.message.get("1.0", "end-1c").strip()
        if message == "":
            self.capacity.set(0)
            self.capacity.configure(progress_color=ACCENT)
            self.capacity_label.configure(
                text=f"Nothing is read from the picture. The box is empty. This picture can hold {available:,} bits.",
                text_color=MUTED,
            )
            return
        needed = (HEADER_LEN + len(message.encode("utf-8")) + TAG_LEN) * 8
        fraction = 0 if available == 0 else min(1, needed / available)
        self.capacity.set(fraction)
        if needed > available:
            self.capacity.configure(progress_color=DANGER)
            self.capacity_label.configure(
                text=f"The message in the box needs {needed:,} bits. This picture holds {available:,}.",
                text_color=DANGER,
            )
        else:
            self.capacity.configure(progress_color=ACCENT)
            percent = 0 if available == 0 else (100 * needed / available)
            if percent < 0.1:
                percent_text = f"{percent:.2f}"
            else:
                percent_text = f"{percent:.1f}"
            self.capacity_label.configure(
                text=f"Message in the box: {needed:,} bits, {percent_text}% of this picture. Old pixels are not counted.",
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
        self._cancel_clear()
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
        suffix = {"png": ".png", "webp": ".webp", "jpg": ".jpg"}[image_format]
        stem = self.cover_path.stem
        marker = "-encrypted-with-stegovault"
        if stem.endswith(marker):
            stem = stem[: -len(marker)]
        suggested = self.cover_path.with_name(f"{stem}{marker}{suffix}")
        selected = filedialog.asksaveasfilename(
            title="Save the new picture",
            initialdir=str(_writable_folder(suggested.parent)),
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
        if not _directory_is_writable(output.parent):
            self._set_status(
                "That folder cannot be written. Save the picture inside your home folder.",
                DANGER_DIM,
                DANGER,
            )
            return
        job = self._begin_job()
        self._set_busy(
            True,
            "Encrypting the message with AES-256-GCM. Press Stop to cancel. Closing the window stops it too.",
        )
        cover = self.cover_path
        worker = threading.Thread(
            target=self._hide_worker,
            args=(cover, output, message, password, image_format, job),
            daemon=True,
        )
        worker.start()

    def _hide_worker(self, cover, output, message, password, image_format, job: int) -> None:
        try:
            report = hide(cover, output, message, password, image_format)
        except (HideError, OSError) as exc:
            text = str(exc)
            self.after(0, lambda: self._finish_error(text, job))
            return
        if job != self._job_id:
            _discard_output(output)
            return
        self.after(0, lambda: self._finish_hide(report, job))

    def _finish_hide(self, report, job: int) -> None:
        if job != self._job_id or not self.winfo_exists():
            _discard_output(report.output_path)
            return
        self.output_path = report.output_path
        self.folder_button.configure(state="normal")
        self._set_status(
            f"Encrypted with StegoVault and saved in {report.output_path}",
            OK_DIM,
            ACCENT,
        )
        self._set_busy(False)
        self._schedule_clear()
        original = self.cover_image
        if original is None:
            return
        caption = f"Original and protected  ·  largest colour change {report.max_channel_change}"

        def work() -> None:
            try:
                protected, _size = _preview_picture(report.output_path)
            except Exception:
                protected = None
            self.after(0, lambda: self._show_saved_pair(job, original, protected, caption))

        threading.Thread(target=work, daemon=True).start()

    def _show_saved_pair(self, job: int, original, protected, caption: str) -> None:
        if job != self._job_id or not self.winfo_exists() or protected is None:
            return
        if self.cover_image is not original:
            return
        self._show_pair(original, protected, caption)

    def _start_reveal(self) -> None:
        if self.cover_path is None:
            self._set_status("Choose the picture that carries the message.", DANGER_DIM, DANGER)
            return
        password = self.password.get()
        if password == "":
            self._set_status("A password is required.", DANGER_DIM, DANGER)
            return
        self._cancel_clear()
        job = self._begin_job()
        self._set_busy(
            True,
            "Decrypting with AES-256-GCM. Press Stop to cancel. Closing the window stops it too.",
        )
        image = self.cover_path
        worker = threading.Thread(target=self._reveal_worker, args=(image, password, job), daemon=True)
        worker.start()

    def _reveal_worker(self, image, password, job: int) -> None:
        try:
            message = reveal(image, password)
        except (HideError, RevealError, OSError) as exc:
            text = str(exc)
            self.after(0, lambda: self._finish_error(text, job))
            return
        self.after(0, lambda: self._finish_reveal(message, job))

    def _finish_reveal(self, message: str, job: int) -> None:
        if job != self._job_id or not self.winfo_exists():
            return
        self.message.delete("1.0", "end")
        self.message.insert("1.0", message)
        self._set_status("The message was revealed. It stays on screen.", OK_DIM, ACCENT)
        self._set_busy(False)

    def _finish_error(self, text: str, job: int) -> None:
        if job != self._job_id or not self.winfo_exists():
            return
        self._set_status(text, DANGER_DIM, DANGER)
        self._set_busy(False)

    def _begin_job(self) -> int:
        self._job_id += 1
        return self._job_id

    def _stop(self) -> None:
        if not self.busy:
            return
        self._job_id += 1
        self._set_busy(False)
        self._set_status("Stopped. Nothing was saved.", PANEL, TEXT)

    def _on_close(self) -> None:
        self._job_id += 1
        self.destroy()

    def _set_busy(self, busy: bool, text: str | None = None) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.mode_switch.configure(state=state)
        self.action.configure(state=state)
        self.stop_button.configure(state="normal" if busy else "disabled")
        if self.mode == "Hide":
            self._update_capacity()
        if text:
            self._set_status(text, "#14283a", "#8ec8ff")

    def _on_secret_typed(self, _event=None) -> None:
        self._cancel_clear()
        self._update_capacity()

    def _fit_controls(self, _event=None) -> None:
        self._fit_wrap(self.password_note, self.password_note.master, 36)
        self._fit_wrap(self.capacity_label, self.capacity_label.master, 36)

    def _fit_meta(self, _event=None) -> None:
        self._fit_wrap(self.meta, self.meta.master, 40)

    def _fit_status(self, event=None) -> None:
        if event is not None and event.widget is not self:
            return
        width = self.status.winfo_width()
        if width < 80:
            return
        target = max(200, width - 28)
        if abs(target - self._status_wrap) < 12:
            return
        self._status_wrap = target
        self.status.configure(wraplength=target, height=72)

    def _fit_wrap(self, label, widget, margin: int) -> None:
        width = widget.winfo_width()
        if width < 80:
            return
        target = max(120, width - margin)
        try:
            current = int(label.cget("wraplength"))
        except (TypeError, ValueError):
            current = 0
        if abs(current - target) < 12:
            return
        label.configure(wraplength=target)

    def _schedule_clear(self) -> None:
        self._cancel_clear()
        self._clear_after = self.after(10000, self._clear_secrets)

    def _cancel_clear(self) -> None:
        if self._clear_after is not None:
            self.after_cancel(self._clear_after)
            self._clear_after = None

    def _clear_secrets(self) -> None:
        self._clear_after = None
        if not self.winfo_exists() or self.busy:
            return
        self._draft = ""
        self.message.delete("1.0", "end")
        self.password.configure(show="•")
        self.eye.configure(text="Show")
        self.password.delete(0, "end")
        if self.mode == "Hide":
            self._update_capacity()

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


def _directory_is_writable(folder: Path) -> bool:
    current = folder
    while not current.exists():
        parent = current.parent
        if parent == current:
            return False
        current = parent
    return os.access(current, os.W_OK | os.X_OK)


def _writable_folder(folder: Path) -> Path:
    if _directory_is_writable(folder):
        return folder
    return Path.home()


def _format_of(path: Path) -> str:
    """Match the format buttons to the file the user opened."""
    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        return "JPG"
    if suffix == ".webp":
        return "WEBP"
    return "PNG"


def _preview_picture(path: Path) -> tuple[Image.Image, tuple[int, int]]:
    """Open a picture away from the window. Colours and transparency stay as they are."""
    with Image.open(path) as source:
        width, height = source.size
        if width < 1 or height < 1:
            raise ValueError("The picture has no pixels.")
        image = source.convert("RGBA")
        if max(width, height) > 1600:
            image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    return image, (width, height)


def _fit(image: Image.Image, max_width: int, max_height: int) -> Image.Image:
    """Shrink only when the picture is larger than the box. Never stretch it."""
    copy = image.copy()
    if copy.width > max_width or copy.height > max_height:
        copy.thumbnail((max(1, max_width), max(1, max_height)), Image.Resampling.LANCZOS)
    return copy


def _letterbox(image: Image.Image, width: int, height: int) -> Image.Image:
    """Centre the picture in one fixed box. Opaque pixels are not recoloured."""
    fitted = _fit(image.convert("RGBA"), width, height)
    canvas = Image.new("RGBA", (width, height), (26, 39, 64, 255))
    canvas.paste(fitted, ((width - fitted.width) // 2, (height - fitted.height) // 2), fitted)
    return canvas.convert("RGB")


def _empty_stage(logo: Image.Image, width: int, height: int) -> Image.Image:
    """The upload box shows the StegoVault logo until a picture is chosen."""
    plate = Image.new("RGBA", (width, height), (26, 39, 64, 255))
    fitted = _fit(logo.convert("RGBA"), min(width - 32, 280), min(max(1, height - 56), 250))
    x = (width - fitted.width) // 2
    y = max(12, (height - fitted.height - 32) // 2)
    plate.paste(fitted, (x, y), fitted)
    plate = plate.convert("RGB")
    draw = ImageDraw.Draw(plate)
    text = "Drop a picture here, or click to browse"
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 15)
    except OSError:
        font = ImageFont.load_default()
    draw.text(((width - font.getlength(text)) / 2, min(height - 26, y + fitted.height + 8)), text, fill=(147, 164, 189), font=font)
    return plate


def _pair(original: Image.Image, protected: Image.Image, max_width: int, max_height: int) -> Image.Image:
    gap = 18
    label_h = 28
    slot_w = max(1, (max_width - gap) // 2)
    slot_h = max(1, max_height - label_h)
    left = _fit(original.convert("RGBA"), slot_w, slot_h)
    right = _fit(protected.convert("RGBA"), slot_w, slot_h)
    canvas = Image.new("RGBA", (max_width, max_height), (26, 39, 64, 255))
    canvas.paste(left, ((slot_w - left.width) // 2, label_h + (slot_h - left.height) // 2), left)
    canvas.paste(right, (slot_w + gap + (slot_w - right.width) // 2, label_h + (slot_h - right.height) // 2), right)
    canvas = canvas.convert("RGB")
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
