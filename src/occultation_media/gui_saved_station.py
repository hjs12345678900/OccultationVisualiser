"""Edit labels and display stretch for a saved station without changing analysis."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk, messagebox

from .gui_localization import Localizer
from .resolve_image_stretch import stretch_settings
from .resolve_station_colors import normalize_color


class SavedStationDialog:
    """Limit imported-station edits to presentation; preserve the full config."""
    def __init__(self, parent, station, on_save, language):
        self.original, self.on_save = station, on_save
        self.window = tk.Toplevel(parent)
        self.window.transient(parent); self.window.grab_set()
        self.ui = Localizer(self.window, language)
        self.window.title(self.ui.text('saved_station'))
        body = ttk.Frame(self.window, padding=16); body.pack(fill='both', expand=True)
        body.columnconfigure(1, weight=1)
        stretch = station.get('image_stretch', {})
        values = {key: station.get(key, '') for key in ('name', 'observer', 'color')}
        values.update(image_stretch_mode=stretch.get('mode', 'auto'),
                      image_black=stretch.get('black', 0), image_white=stretch.get('white', 255),
                      image_strength=stretch.get('strength', 8))
        self.initial = {key: str(value) for key, value in values.items()}
        self.values = {key: tk.StringVar(value=str(value)) for key, value in values.items()}
        labels = ['station_name', 'observer_name', 'station_color', 'image_stretch_mode',
                  'image_black', 'image_white', 'image_strength']
        for row, (key, label) in enumerate(zip(values, labels)):
            self.ui.label(body, label).grid(row=row, column=0, sticky='w', padx=5, pady=6)
            widget = (self.ui.combo(body, self.values[key], [(v, 'stretch_'+v) for v in ('auto', 'full', 'manual')])
                      if key == 'image_stretch_mode' else ttk.Entry(body, textvariable=self.values[key], width=35))
            widget.grid(row=row, column=1, sticky='ew')
        self.ui.label(body, 'saved_station_help', wraplength=540).grid(row=7, column=0, columnspan=2, pady=12)
        self.ui.button(body, 'save_station', command=self.save).grid(row=8, column=1, sticky='e')

    def save(self):
        values = {key: value.get().strip() for key, value in self.values.items()}
        try:
            if not values['name']:
                raise ValueError(self.ui.text('station_name'))
            result = deepcopy(self.original)
            result.update(name=values['name'], observer=values['observer'], color=normalize_color(values['color']))
            stretch = {'mode': values['image_stretch_mode'], 'strength': float(values['image_strength'])}
            if stretch['mode'] == 'manual':
                stretch.update(black=float(values['image_black']), white=float(values['image_white']))
            if any(values[key] != self.initial[key] for key in values if key.startswith('image_')):
                result['image_stretch'] = dict(self.original.get('image_stretch', {}), **stretch_settings({'image_stretch': stretch}))
        except ValueError as exc:
            messagebox.showerror(self.ui.text('saved_station'), str(exc), parent=self.window); return
        self.on_save(result); self.window.destroy()
