"""Desktop project actions shared by canonical imports and manual station entry."""
from copy import deepcopy
from tkinter import filedialog, messagebox

from .desktop_project import (form_values, station_summaries, read_project, write_project,
                              write_manual_project, presentation_config)
from .gui_config import build_config
from .gui_observer import DEFAULTS


class ProjectActions:
    def project_state(self):
        """Collect editable project data without validating a work in progress."""
        return ({key: field.get() for key, field in self.fields.items()},
                self.observers, self.canonical_config)

    def mark_project_saved(self):
        self.saved_state = deepcopy(self.project_state())

    def confirm_project_change(self):
        if self.project_state() == self.saved_state:
            return True
        answer = messagebox.askyesnocancel(
            self.tr('save_project'), self.tr('save_before_switch'), parent=self.root)
        if answer is None:
            return False
        return self.save_project() if answer else True

    def current_config(self, quality_only=False):
        """Return presentation edits on a preserved import, or a manual config."""
        fields = {key: value.get() for key, value in self.fields.items()}
        if self.canonical_config is not None:
            return presentation_config(self.canonical_config, fields)
        cfg = build_config(fields, self.observers, quality_only)
        cfg['formats'] = fields.get('formats', 'mp4,gif').split(',')
        return cfg

    def use_config(self, cfg):
        """Display a fully specified saved config without rebuilding time metadata."""
        self.canonical_config = deepcopy(cfg)
        for key, value in form_values(cfg).items():
            if key in self.fields: self.fields[key].set(value)
        self.observers = station_summaries(cfg)
        self.refresh(); self.imported_identity(True)

    def imported_identity(self, imported):
        for widget in getattr(self, 'identity_widgets', []):
            widget.configure(state='readonly' if imported else 'normal')
        if hasattr(self, 'project_note'):
            self.project_note.set(self.tr('imported_project') if imported else self.tr('manual_project'))

    def new_project(self):
        if self.confirm_project_change():
            self.reset_manual_project()
            self.mark_project_saved()

    def reset_manual_project(self):
        self.canonical_config = None; self.observers = []
        defaults = form_values({'stations': [], 'window_mode': 'full', 'gap_mode': 'accelerate', 'formats': ['mp4']})
        for key, value in defaults.items():
            if key in self.fields: self.fields[key].set(value)
        self.refresh(); self.imported_identity(False)

    def import_analysis(self):
        from .gui_analysis_import import AnalysisImportDialog
        def open_result(cfg):
            if self.confirm_project_change():
                self.use_config(cfg)
                # An imported result still needs its own saved project.
                self.saved_state = None

        AnalysisImportDialog(self.root, self.ui_language, open_result, self.fields['output_root'].get())

    def save_project(self):
        path = filedialog.asksaveasfilename(parent=self.root, title=self.tr('save_project'),
            defaultextension='.json', filetypes=[('JSON', '*.json')])
        if not path: return False
        try:
            if self.canonical_config is None:
                fields = {key: value.get() for key, value in self.fields.items()}
                write_manual_project(path, fields, self.observers, self.ui_language.get())
            else:
                write_project(path, self.current_config(), self.ui_language.get())
        except Exception as exc:
            messagebox.showerror(self.tr('save_project'), str(exc), parent=self.root)
            return False
        self.mark_project_saved()
        return True

    def load_project(self, path):
        cfg, event, observers, language = read_project(path)
        if not self.confirm_project_change():
            return
        if cfg is not None: self.use_config(cfg)
        else:
            self.reset_manual_project()
            for key, value in event.items():
                if key in self.fields: self.fields[key].set(str(value))
            self.observers = observers; self.refresh()
        if language in ('中文', 'English'): self.ui_language.set(language)
        self.mark_project_saved()

    def open_project(self):
        path = filedialog.askopenfilename(parent=self.root, title=self.tr('open_project'), filetypes=[('JSON', '*.json')])
        if path:
            try: self.load_project(path)
            except Exception as exc: messagebox.showerror(self.tr('open_project'), str(exc), parent=self.root)

    def add_observer(self):
        from .gui_observer import ObserverDialog
        if len(self.observers) >= 8:
            messagebox.showerror(self.tr('stations_title'), 'Maximum 8', parent=self.root); return
        def save(values):
            if self.canonical_config is not None:
                try:
                    fields = {k: v.get() for k, v in self.fields.items()}
                    fields.update(window_mode='full', station_order='input', shadow_enabled='0')
                    station = build_config(fields, [values])['stations'][0]
                except Exception as exc:
                    messagebox.showerror(self.tr('add'), str(exc), parent=self.root); return False
                self.canonical_config['stations'].append(station)
            self.observers.append(values); self.refresh()
        ObserverDialog(self.root, dict(DEFAULTS, name=f'Station {len(self.observers)+1}'), save, self.ui_language)

    def edit_observer(self):
        selected = self.tree.selection()
        if not selected: return
        index = int(selected[0])
        if self.canonical_config is not None:
            from .gui_saved_station import SavedStationDialog
            def saved(values):
                self.canonical_config['stations'][index] = values
                self.observers = station_summaries(self.canonical_config); self.refresh()
            SavedStationDialog(self.root, self.canonical_config['stations'][index], saved, self.ui_language)
        else:
            from .gui_observer import ObserverDialog
            def saved(values): self.observers[index] = values; self.refresh()
            ObserverDialog(self.root, self.observers[index], saved, self.ui_language)

    def delete_observer(self):
        selected = self.tree.selection()
        if selected:
            index = int(selected[0]); self.observers.pop(index)
            if self.canonical_config is not None: self.canonical_config['stations'].pop(index)
            self.refresh()

    def show_media(self):
        from .gui_media_preview import MediaPreviewDialog
        try: MediaPreviewDialog(self.root, self.output/'media', self.ui_language)
        except Exception as exc: messagebox.showerror(self.tr('preview'), str(exc), parent=self.root)

    def reports(self):
        from .gui_report_delivery import ReportDeliveryDialog
        ReportDeliveryDialog(self.root, self.ui_language, self.fields['output_root'].get())
