"""Event/project actions, independent of localized widget construction."""
from datetime import datetime,timezone
from pathlib import Path
import json
import tkinter as tk
from .gui_error_text import error_text
from tkinter import filedialog,messagebox
from .desktop_controls import JobControls
from .desktop_project_actions import ProjectActions
from .desktop_job import start_job
from .gui_localization import Localizer
from .gui_event_workspace import build_workspace
from .protect_observation_inputs import protect_destination


class App(ProjectActions, JobControls):
    """Shared event fields and independently editable observer inputs."""
    def __init__(self,root):
        self.root=root;self.process=None;self.output=None;self.observers=[]
        self.canonical_config=None
        self.ui_language=tk.StringVar(value='English');self.status_key='idle'
        self.labels=[];self.combos=[];self.fields={}
        self.i18n=Localizer(root,self.ui_language)
        build_workspace(self)
        self.mark_project_saved()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i,o in enumerate(self.observers):
            coordinates=', '.join(o.get(k,'') for k in ('latitude_deg','longitude_deg')).strip(', ')
            self.tree.insert('','end',iid=str(i),text=o['name'],values=(o.get('observer','') or '—',o['mode'],Path(o['curve']).name,coordinates or '—',o['predicted_utc'] or '—'))

    def start(self,verify_only=False,quality_only=False,preview_only=False):
        try:
            self.verify_only=verify_only;self.quality_only=quality_only
            self.preview_only=preview_only
            cfg=self.current_config(quality_only)
            output=Path(cfg['output_root'])/datetime.now(timezone.utc).strftime('occultation_%Y%m%d_%H%M%S_%f')
            protect_destination(cfg,output)
            output.mkdir(parents=True,exist_ok=False)
            config=output/'config.json';config.write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf-8')
            argv=['--media-config',str(config),'--output-dir',str(output/'media')]
            if verify_only:argv.append('--verify-only')
            if quality_only:argv.append('--quality-only')
            if preview_only:argv.append('--preview-only')
            self.process=start_job(argv,output)
            self.output=output
        except Exception as exc:messagebox.showerror(self.tr('cannot_start'),error_text(exc,self.ui_language.get()),parent=self.root);return
        self.begin_poll()

    def show_quality(self):
        path=self.output/'media/quality_report.json' if self.output else None
        if path is None or not path.exists():
            chosen=filedialog.askopenfilename(parent=self.root,title=self.tr('choose_quality'),filetypes=[('JSON','*.json')])
            if not chosen:return
            path=Path(chosen)
        try:
            from .gui_quality import QualityDialog
            QualityDialog(self.root,path,self.ui_language)
        except Exception as exc:messagebox.showerror(self.tr('quality_title'),error_text(exc,self.ui_language.get()),parent=self.root)

    def show_cover(self,auto_close_ms=None):
        from .gui_branding import CoverDialog
        return CoverDialog(self.root,self.ui_language,auto_close_ms)


def run(smoke=False,project=None):
    from tkinterdnd2 import TkinterDnD
    root=TkinterDnD.Tk();app=App(root)
    if project:
        def load():
            try:app.load_project(project)
            except Exception as exc:messagebox.showerror(app.tr('open_project'),str(exc),parent=root)
        root.after(50,load)
    elif not smoke:root.after(50,lambda:app.show_cover(auto_close_ms=1200))
    if smoke:root.after(1500,root.destroy)
    root.mainloop()
