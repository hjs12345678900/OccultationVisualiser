"""Import a selected native analysis run in a background, read-only operation."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from .gui_localization import Localizer
from .import_analysis_run import import_analysis_run


class AnalysisImportDialog:
    """Ask for run identity once; never execute PyMovie or PyOTE."""
    def __init__(self, parent, language, on_import, output_root=''):
        self.window = tk.Toplevel(parent); self.window.transient(parent)
        self.window.grab_set(); self.ui = Localizer(self.window, language)
        self.window.title(self.ui.text('import_analysis'))
        self.callback = on_import; self.executor = None
        self.values = {key: tk.StringVar(value=value) for key, value in
                       [('run', ''), ('mode', 'raw'), ('source', ''), ('output', output_root)]}
        body = ttk.Frame(self.window, padding=16); body.pack(fill='both', expand=True)
        body.columnconfigure(1, weight=1)
        for row, key, label in [(0, 'run', 'analysis_run'), (2, 'source', 'relocated_source'), (3, 'output', 'output')]:
            self.ui.label(body, label).grid(row=row, column=0, sticky='w', pady=6)
            ttk.Entry(body, textvariable=self.values[key], width=56).grid(row=row, column=1, sticky='ew', padx=8)
            self.ui.button(body, 'browse', command=lambda k=key: self.browse(k)).grid(row=row, column=2)
        self.ui.label(body, 'data_mode').grid(row=1, column=0, sticky='w', pady=6)
        ttk.Combobox(body, textvariable=self.values['mode'], values=('raw', 'C3', 'C4'), state='readonly').grid(row=1, column=1, sticky='ew', padx=8)
        self.ui.label(body, 'analysis_import_help', wraplength=660).grid(row=4, column=0, columnspan=3, pady=12)
        self.status = tk.StringVar(); ttk.Label(body, textvariable=self.status, wraplength=660).grid(row=5, column=0, columnspan=3)
        self.button = self.ui.button(body, 'import_analysis', command=self.start)
        self.button.grid(row=6, column=2, pady=8)
        self.window.protocol('WM_DELETE_WINDOW', self.close)

    def browse(self, key):
        chooser = filedialog.askopenfilename if key == 'source' else filedialog.askdirectory
        path = chooser(parent=self.window)
        if path: self.values[key].set(path)

    def start(self):
        values = {key: value.get().strip() for key, value in self.values.items()}
        if not values['run']:
            self.status.set(self.ui.text('analysis_run')); return
        self.button.configure(state='disabled'); self.status.set(self.ui.text('import_reading'))
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.future = self.executor.submit(import_analysis_run, Path(values['run']),
            mode=values['mode'], source_override=values['source'] or None,
            output_root=values['output'] or None)
        self.window.after(100, self.poll)

    def poll(self):
        if not self.future.done(): self.window.after(100, self.poll); return
        self.executor.shutdown(wait=False)
        try: cfg = self.future.result()
        except Exception as exc:
            messagebox.showerror(self.ui.text('import_analysis'), str(exc), parent=self.window)
            self.button.configure(state='normal'); self.status.set(''); return
        self.callback(cfg); self.window.destroy()

    def close(self):
        if self.executor: self.executor.shutdown(wait=False, cancel_futures=True)
        self.window.destroy()
