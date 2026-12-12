"""Inspect actual generated PNG previews and open exported videos locally."""
import json
from pathlib import Path
import tkinter as tk
from .gui_viewport import fit_window
from tkinter import ttk
from PIL import Image, ImageTk

from .desktop_job import open_folder
from .gui_localization import Localizer


class MediaPreviewDialog:
    """Display saved output images; do not recompute any rendering or analysis."""
    def __init__(self, parent, output, language):
        metadata = json.loads((Path(output)/'media_metadata.json').read_text(encoding='utf-8'))
        self.entries = []
        media_files = []
        for locale, result in metadata.get('outputs', {}).items():
            for key in ('preview', 'contact_sheet'):
                if result.get(key): self.entries.append((locale, key, result[key]))
            for stage in result.get('stage_images', []):
                self.entries.append((locale, stage['utc'], stage['path']))
            for extension in ('mp4', 'gif'):
                if result.get(extension):
                    media_files.append((locale, extension, result[extension]))
        if not self.entries: raise ValueError('No preview images in this run / 本次任务没有预览图')
        self.window = tk.Toplevel(parent); self.window.transient(parent)
        self.ui = Localizer(self.window, language); self.window.title(self.ui.text('preview'))
        width, height = fit_window(self.window, 1040, 780)
        self.image_bounds = (max(1, width - 50), max(1, height - 160))
        body = ttk.Frame(self.window, padding=12); body.pack(fill='both', expand=True)
        self.ui.label(body, 'preview_only_note' if metadata.get('preview_only') else 'export_ready').pack(anchor='w')
        self.selector = ttk.Combobox(body, state='readonly', width=70)
        def translate_choices():
            index = max(0, self.selector.current())
            labels = [f'{locale} · ' + (self.ui.text('preview_' + label)
                      if label in ('preview', 'contact_sheet') else label)
                      for locale, label, _ in self.entries]
            self.selector.configure(values=labels)
            self.selector.current(index)
        self.ui.callbacks.append(translate_choices)
        translate_choices()
        self.selector.pack(fill='x', pady=10); self.selector.current(0)
        self.selector.bind('<<ComboboxSelected>>', self.show)
        actions = ttk.Frame(body); actions.pack(side='bottom', fill='x', pady=8)
        self.canvas = ttk.Label(body, anchor='center'); self.canvas.pack(fill='both', expand=True)
        for locale, extension, path in media_files:
            button = ttk.Button(actions, command=lambda p=path: open_folder(p))
            def translate_button(b=button, ext=extension, lang=locale):
                b.configure(text=self.ui.text('play_' + ext) + ' · ' + lang)
            self.ui.callbacks.append(translate_button)
            translate_button()
            button.pack(side='left', padx=4)
        self.ui.button(actions, 'reveal', command=lambda: open_folder(output)).pack(side='right')
        self.show()

    def show(self, event=None):
        path = self.entries[self.selector.current()][2]
        with Image.open(path) as source:
            image = source.convert('RGB'); image.thumbnail(self.image_bounds, Image.Resampling.LANCZOS)
        self.photo = ImageTk.PhotoImage(image, master=self.window)
        self.canvas.configure(image=self.photo)
