"""Lay out the shared event form and its visible language selector."""
from datetime import datetime,timezone
import tkinter as tk
from .gui_hover_help import attach_help
from tkinter import ttk
from .gui_path_entry import path_entry
from .gui_viewport import fit_window, scrollable_form
from .gui_timeline import timeline_controls
from .desktop_job import open_folder
from .record_media_run import version
from .gui_branding import brand_photo,set_window_icon


def build_workspace(app):
    """Bind localized captions to stable application fields and actions."""
    root,ui=app.root,app.i18n
    root.title('OccultationVisualiser '+version())
    fit_window(root, 1100, 950)
    set_window_icon(root)
    shell=ttk.Frame(root);shell.pack(fill='both',expand=True)
    body, app.workspace_canvas = scrollable_form(shell, padding=14)
    header=ttk.Frame(body);header.pack(fill='x')
    app.header_icon=brand_photo(root,'icon.png',(46,46))
    ttk.Label(header,image=app.header_icon).pack(side='left',padx=(0,8))
    ttk.Label(header,text='OccultationVisualiser',font=('',22,'bold')).pack(side='left')
    ui.button(header,'cover_title',command=app.show_cover).pack(side='left',padx=12)
    switch=ttk.LabelFrame(header,text='界面语言 / UI language',padding=7);switch.pack(side='right')
    app.language_picker=ttk.Combobox(switch,textvariable=app.ui_language,values=('中文','English'),state='readonly',width=12,font=('',13,'bold'))
    app.language_picker.pack();app.language_picker.bind('<<ComboboxSelected>>',app.change_language)
    ui.label(body,'workflow').pack(anchor='w',pady=5)
    imports=ttk.Frame(body);imports.pack(fill='x',pady=6)
    app.project_buttons=[]
    for key,action in [('new_project',app.new_project),('open_project',app.open_project),('import_analysis',app.import_analysis),('save_project',app.save_project),('reports',app.reports)]:
        button=ui.button(imports,key,command=action);button.pack(side='left',padx=(0,8));app.project_buttons.append(button)
    app.project_note=tk.StringVar(value=app.tr('manual_project'))
    ttk.Label(body,textvariable=app.project_note,wraplength=1000).pack(anchor='w',pady=(0,6))
    ui.callbacks.append(lambda:app.imported_identity(app.canonical_config is not None))
    event=ui.bind(ttk.LabelFrame(body,padding=8),'event_title');event.pack(fill='x')
    app.identity_widgets=[]
    for i,(key,label,default) in enumerate([('event','event_name',''),('target','target_name',''),('date_utc','utc_date',''),('step_s','display_step','0.2')]):
        row,col=divmod(i,2);app.fields[key]=tk.StringVar(value=default)
        ui.label(event,label).grid(row=row,column=col*2,sticky='w',padx=4,pady=3)
        widget=attach_help(ttk.Entry(event,textvariable=app.fields[key]),ui,label)
        widget.grid(row=row,column=col*2+1,sticky='ew',padx=4)
        if key in ('target','date_utc'):app.identity_widgets.append(widget)
    app.fields['language']=tk.StringVar(value='en')
    ui.label(event,'export_language').grid(row=2,column=0,sticky='w',padx=4)
    attach_help(ui.combo(event,app.fields['language'],[(k,k) for k in ('both','zh','en')]),ui,'export_language').grid(row=2,column=1,sticky='ew')
    app.fields['formats']=tk.StringVar(value='mp4')
    ui.label(event,'formats').grid(row=2,column=2,sticky='w',padx=4)
    ui.combo(event,app.fields['formats'],[('mp4','format_mp4'),('gif','format_gif'),('mp4,gif','format_both')]).grid(row=2,column=3,sticky='ew')
    for c in (1,3):event.columnconfigure(c,weight=1)
    ui.label(event,'event_help',wraplength=1000).grid(row=3,column=0,columnspan=4,sticky='w',pady=4)
    from .gui_shadow_simulation import PredictionDialog
    def open_prediction():
        PredictionDialog(root, app.fields, ui, locked_identity=app.canonical_config)
    ui.button(event,'import_prediction',command=open_prediction).grid(row=4,column=0,columnspan=4,sticky='w',pady=4)
    app.timeline_widgets=timeline_controls(body,app.fields,ui)
    output=ttk.Frame(body);output.pack(fill='x',pady=6);output.columnconfigure(1,weight=1)
    app.fields['output_root']=tk.StringVar();path_entry(output,app.fields['output_root'],0,'output',True,ui)
    stations=ui.bind(ttk.LabelFrame(body,padding=8),'stations_title');stations.pack(fill='both',expand=True)
    app.tree=ttk.Treeview(stations,columns=('observer','mode','curve','coordinates','expected'),show='tree headings',height=4,selectmode='browse')
    headings=[('#0','station',130),('observer','observer_col',150),('mode','curve_kind',110),('curve','curve_file',200),('coordinates','coordinates',200),('expected','predicted_col',140)]
    def translated_tree():
        for key,label,width in headings:app.tree.heading(key,text=ui.text(label));app.tree.column(key,width=width)
    ui.callbacks.append(translated_tree);translated_tree()
    app.tree.pack(fill='both',expand=True);app.tree.bind('<Double-1>',lambda _:app.edit_observer())
    row=ttk.Frame(stations);row.pack(fill='x',pady=5)
    for label,action in [('add',app.add_observer),('edit',app.edit_observer),('delete',app.delete_observer)]:ui.button(row,label,command=action).pack(side='left',padx=3)
    app.quality=ui.button(row,'quality',command=lambda:app.start(quality_only=True));app.quality.pack(side='left',padx=8)
    ui.button(row,'view_quality',command=app.show_quality).pack(side='left')
    app.config_generate=ui.button(row,'verify',command=lambda:app.start(True));app.config_generate.pack(side='left',padx=8)
    ui.label(body,'timestamp_note',wraplength=1000).pack(anchor='w',pady=5)
    actions=ttk.Frame(body);actions.pack(fill='x',pady=4)
    app.preview=ui.button(actions,'preview',command=lambda:app.start(preview_only=True));app.preview.pack(side='left',padx=(0,8))
    app.generate=ui.button(actions,'generate',command=app.start);app.generate.pack(side='left')
    app.cancel=ui.button(actions,'cancel',command=app.stop,state='disabled');app.cancel.pack(side='left')
    app.reveal=ui.button(actions,'reveal',command=lambda:open_folder(app.output),state='disabled');app.reveal.pack(side='left',padx=5)
    app.status=tk.StringVar(value=app.tr('idle'));ttk.Label(body,textvariable=app.status).pack(anchor='w')
    ui.callbacks.append(lambda:app.status.set(app.tr(app.status_key)))
    app.progress=ttk.Progressbar(body,mode='indeterminate');app.progress.pack(fill='x',pady=4)
    app.log=tk.Text(body,height=3,wrap='word',state='disabled');app.log.pack(fill='x')
    ui.callbacks.append(app.refresh_log)
    from .gui_shadow_simulation import simulation_controls
    app.simulation_panel=simulation_controls(body,app.fields,ui,open_prediction)
    root.protocol('WM_DELETE_WINDOW',app.close)
