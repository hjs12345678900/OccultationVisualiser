"""Keep desktop forms and their actions reachable on smaller displays."""
import tkinter as tk
from tkinter import ttk


def fit_window(window, width, height):
    """Leave space for the window manager and allow manual resizing."""
    width = min(width, max(1, window.winfo_screenwidth() - 32))
    height = min(height, max(1, window.winfo_screenheight() - 96))
    window.geometry(f'{width}x{height}')
    window.minsize(min(640, width), min(430, height))
    return width, height


def scrollable_form(parent, padding):
    """Fit the form to its viewport, exposing scrollbars only on overflow."""
    parent.rowconfigure(0, weight=1)
    parent.columnconfigure(0, weight=1)
    canvas = tk.Canvas(parent, highlightthickness=0)
    canvas.grid(row=0, column=0, sticky='nsew')
    vertical = ttk.Scrollbar(parent, orient='vertical', command=canvas.yview)
    horizontal = ttk.Scrollbar(parent, orient='horizontal', command=canvas.xview)
    vertical.grid(row=0, column=1, sticky='ns')
    horizontal.grid(row=1, column=0, sticky='ew')

    def set_scroll(bar, first, last):
        bar.set(first, last)
        if float(first) == 0 and float(last) == 1:
            bar.grid_remove()
        else:
            bar.grid()

    canvas.configure(xscrollcommand=lambda a, b: set_scroll(horizontal, a, b),
                     yscrollcommand=lambda a, b: set_scroll(vertical, a, b))
    body = ttk.Frame(canvas, padding=padding)
    item = canvas.create_window((0, 0), window=body, anchor='nw')

    def resize(event):
        width = max(canvas.winfo_width(), body.winfo_reqwidth())
        canvas.itemconfigure(item, width=width)
        canvas.configure(scrollregion=canvas.bbox('all'))

    body.bind('<Configure>', resize)
    canvas.bind('<Configure>', resize)

    def wheel(event):
        if not canvas.winfo_ismapped() or event.widget.winfo_class() in ('Text', 'Treeview', 'TCombobox'):
            return
        if getattr(event, 'num', None) in (4, 5):
            units = -1 if event.num == 4 else 1
        else:
            units = int(-event.delta / 120) if abs(event.delta) >= 120 else -int(event.delta)
        canvas.yview_scroll(units, 'units')

    window = parent.winfo_toplevel()
    for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
        window.bind(sequence, wheel, add='+')
    return body, canvas
