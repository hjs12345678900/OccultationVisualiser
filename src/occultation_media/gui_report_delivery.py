"""Prepare reports from explicit evidence JSON through the unchanged report tool."""
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from .desktop_job import start_job, cancel_job, open_folder
from .gui_localization import Localizer
from .report_package import CURRENT_REPORT_VALIDATOR
from .report_input import inspect_report_input
from .report_delivery import validate_report_delivery_paths


class ReportDeliveryDialog:
    """Inspect missing fields, run a separate report job, and expose its receipt."""
    def __init__(self, parent, language, output_root='', *, package=False, tool=None, interpreter=None):
        self.package = package
        self.window = tk.Toplevel(parent)
        self.window.transient(parent)
        self.ui = Localizer(self.window, language)
        self.window.title(self.ui.text('package_open' if package else 'reports'))
        self.process = None
        self.output = None
        self.delivery = None
        installed = str(CURRENT_REPORT_VALIDATOR) if CURRENT_REPORT_VALIDATOR.is_file() else ''
        if interpreter is None:
            interpreter = '' if getattr(sys, 'frozen', False) else sys.executable
        values = dict(config='', tool=installed if tool is None else tool, python=interpreter, output=output_root)
        fields = [('config', 'package_manifest' if package else 'report_input'), ('tool', 'report_tool')]
        if package:
            values['validator'] = installed
            fields.append(('validator', 'package_verifier'))
        fields.extend([('python', 'report_python'), ('output', 'package_output' if package else 'output')])
        self.values = {key: tk.StringVar(value=value) for key, value in values.items()}
        body = ttk.Frame(self.window, padding=16)
        body.pack(fill='both', expand=True)
        body.columnconfigure(1, weight=1)
        for row, (key, label) in enumerate(fields):
            self.ui.label(body, label).grid(row=row, column=0, sticky='w', pady=6)
            ttk.Entry(body, textvariable=self.values[key], width=58).grid(row=row, column=1, sticky='ew', padx=8)
            self.ui.button(body, 'browse', command=lambda k=key: self.browse(k)).grid(row=row, column=2)
        row = len(fields)
        self.ui.label(body, 'package_help' if package else 'report_help', wraplength=700).grid(
            row=row, column=0, columnspan=3, pady=12)
        self.details = tk.Text(body, height=8 if package else 12, width=84, wrap='word', state='disabled')
        self.details.grid(row=row+1, column=0, columnspan=3, sticky='nsew')
        body.rowconfigure(row+1, weight=1)
        actions = ttk.Frame(body)
        actions.grid(row=row+2, column=0, columnspan=3, sticky='ew', pady=10)
        self.inspect_button = None
        if not package:
            self.inspect_button = self.ui.button(actions, 'report_inspect', command=self.inspect)
            self.inspect_button.pack(side='left')
        self.generate = self.ui.button(actions, 'package_create' if package else 'report_generate', command=self.start)
        self.generate.pack(side='left', padx=8)
        self.reveal = self.ui.button(actions, 'reveal', command=lambda: open_folder(self.delivery or self.output),
                                     state='disabled')
        self.reveal.pack(side='left')
        if not package:
            self.ui.button(actions, 'package_open', command=self.open_package).pack(side='right', padx=8)
        self.window.protocol('WM_DELETE_WINDOW', self.close)
        self.window.bind('<Destroy>', self.cancel_on_destroy, add='+')

    def open_package(self):
        return ReportDeliveryDialog(self.window, self.ui.language, self.values['output'].get(), package=True,
                                    tool=self.values['tool'].get(), interpreter=self.values['python'].get())

    def browse(self, key):
        if key == 'output':
            path = filedialog.askdirectory(parent=self.window)
        elif key == 'config':
            path = filedialog.askopenfilename(parent=self.window, filetypes=[('JSON', '*.json'), ('*', '*')])
        else:
            path = filedialog.askopenfilename(parent=self.window)
        if path:
            self.values[key].set(path)
            if key == 'config' and not self.package:
                self.inspect()

    def display(self, value):
        self.details.configure(state='normal'); self.details.delete('1.0', 'end')
        self.details.insert('end', value); self.details.configure(state='disabled')

    def inspect(self):
        result = inspect_report_input(self.values['config'].get().strip())
        lines = [self.ui.text('report_ready' if result['status'] == 'eligible_for_generation' else 'report_draft')]
        if result['outcome']: lines.append('Outcome: '+str(result['outcome']))
        lines += [f'{key}: {value}' for key, value in result['supplied_corrected_contacts'].items()]
        lines += ['Missing: '+key for key in result['missing']] + result['errors'] + ['Review: '+w for w in result.get('warnings', [])]
        self.display('\n'.join(lines)); return result

    def start(self):
        self.delivery = None
        self.output = None
        self.reveal.configure(state='disabled')
        if not self.package and self.inspect()['status'] != 'eligible_for_generation':
            return
        values = {key: value.get().strip() for key, value in self.values.items()}
        try:
            if not values['output'] or not values['tool']:
                raise ValueError(self.ui.text('report_choose_paths'))
            if not values['python']: raise ValueError(self.ui.text('report_python'))
            validator = None
            if self.package:
                if not Path(values['config']).expanduser().is_file():
                    raise ValueError(self.ui.text('package_choose_manifest'))
                validator = Path(values['validator']).expanduser().resolve()
                if not validator.is_file() or validator.suffix.lower() != '.py':
                    raise ValueError(self.ui.text('package_choose_verifier'))
            refs = [validator] if self.package else None
            paths = validate_report_delivery_paths(values['config'], values['tool'], values['output'], refs,
                                                    python_executable=values['python'])
            root = Path(paths['output_root'])
            self.output = root/datetime.now(timezone.utc).strftime('report_job_%Y%m%d_%H%M%S_%f')
            self.output.mkdir(parents=True, exist_ok=False)
            argv = ['--report-delivery', 'package' if self.package else 'generate', paths['config'],
                    '--tool', paths['tool'], '--python', paths['python']]
            if self.package:
                argv.extend(['--validator', str(validator), '--output', str(self.output / 'package')])
            else:
                argv.extend(['--output-root', str(root / 'reports')])
            self.process = start_job(argv, self.output)
        except Exception as exc:
            messagebox.showerror(self.ui.text('reports'), str(exc), parent=self.window); return
        self.generate.configure(state='disabled')
        if self.inspect_button:
            self.inspect_button.configure(state='disabled')
        self.reveal.configure(state='normal'); self.display(self.ui.text('running'))
        self.window.after(200, self.poll)

    def poll(self):
        if self.process.poll() is None: self.window.after(300, self.poll); return
        self.generate.configure(state='normal')
        if self.inspect_button:
            self.inspect_button.configure(state='normal')
        result_path = self.output/'result.json'
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            result = {}
        if not isinstance(result, dict):
            result = {}
        if result.get('ok') and result.get('output'):
            self.delivery = Path(result['output'])
            message = self.ui.text('package_done' if self.package else 'report_verified')
            self.display(message + '\n' + str(self.delivery))
        else:
            log = self.output/'run.log'
            error = result.get('error')
            if not error or error == '1':
                error = log.read_text(encoding='utf-8', errors='replace')[-6000:] if log.is_file() else ''
            self.display(self.ui.text('failed') + ('\n' + error if error else ''))

    def cancel_on_destroy(self, event):
        if event.widget is self.window and self.process and self.process.poll() is None:
            cancel_job(self.process)

    def close(self):
        self.window.destroy()
