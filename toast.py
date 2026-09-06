"""
toast.py — HOROWA AI toast notifications (Part 17)

ToastManager.show(kind, title, message=None) queues a compact card
that slides in bottom-right, auto-dismisses, and stacks cleanly.
"""
import customtkinter as ctk
import design_tokens as dt
from anim_utils import DUR_MED

_KIND = {
    "success": dict(color=dt.GREEN,  icon="✓"),
    "error":   dict(color=dt.RED,    icon="✕"),
    "info":    dict(color=dt.ACCENT, icon="ⓘ"),
    "warning": dict(color=dt.ORANGE, icon="⚠"),
    "voice":   dict(color=dt.ACCENT, icon="🎙"),
}

_W, _H_GAP, _MARGIN, _LIFETIME = 300, 8, 20, 4000


class _Toast(ctk.CTkFrame):
    def __init__(self, manager, kind, title, message):
        super().__init__(manager.root, width=_W, fg_color=dt.SURFACE_2,
                          corner_radius=12, border_width=1,
                          border_color=dt.BORDER_2)
        self.manager = manager
        info = _KIND.get(kind, _KIND["info"])
        self.pack_propagate(False)

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="both", expand=True, padx=12, pady=10)

        ctk.CTkLabel(row, text=info["icon"], font=(dt.FONT_UI, 14, "bold"),
                     text_color=info["color"], width=22).pack(side="left")

        col = ctk.CTkFrame(row, fg_color="transparent")
        col.pack(side="left", fill="both", expand=True, padx=(6, 4))
        ctk.CTkLabel(col, text=title, font=(dt.FONT_UI, 11, "bold"),
                     text_color=dt.TEXT_HI, anchor="w").pack(anchor="w")
        if message:
            ctk.CTkLabel(col, text=message, font=(dt.FONT_UI, 10),
                         text_color=dt.TEXT_MED, anchor="w", wraplength=200,
                         justify="left").pack(anchor="w")

        ctk.CTkButton(row, text="✕", width=18, height=18, font=(dt.FONT_UI, 9),
                     fg_color="transparent", text_color=dt.TEXT_LOW,
                     hover_color=dt.SURFACE_3, corner_radius=4,
                     command=self.dismiss).pack(side="right", anchor="n")

        self._x = 0
        self._target_y = 0
        self._start_y = 0
        self._dismiss_job = None

    def dismiss(self, e=None):
        if self._dismiss_job:
            try: self.after_cancel(self._dismiss_job)
            except Exception: pass
        self.manager._remove(self)


class ToastManager:
    """One instance per root window. root.toasts = ToastManager(root)."""

    def __init__(self, root):
        self.root = root
        self._active = []

    def show(self, kind, title, message=None, lifetime=_LIFETIME):
        toast = _Toast(self, kind, title, message)
        toast.update_idletasks()
        h = max(48, toast.winfo_reqheight())
        toast.configure(height=h)
        self._active.append(toast)
        self._reflow(animate_new=toast)
        toast._dismiss_job = self.root.after(lifetime, toast.dismiss)
        return toast

    def _reflow(self, animate_new=None):
        rw = self.root.winfo_width() or self.root.winfo_reqwidth()
        rh = self.root.winfo_height() or self.root.winfo_reqheight()
        y = rh - _MARGIN
        for t in reversed(self._active):
            h = t.winfo_reqheight() or 56
            y -= h
            x = rw - _W - _MARGIN
            if t is animate_new:
                self._slide_in(t, x, y)
            else:
                t.place(x=x, y=y)
            y -= _H_GAP

    def _slide_in(self, toast, x, y_target, steps=8, i=0):
        y_start = y_target + 24
        if i == 0:
            toast.place(x=x, y=y_start)
        t = (i + 1) / steps
        t = 1 - (1 - t) ** 2
        y = int(y_start + (y_target - y_start) * t)
        toast.place(x=x, y=y)
        if i < steps - 1:
            self.root.after(DUR_MED // steps, lambda: self._slide_in(toast, x, y_target, steps, i + 1))

    def _remove(self, toast):
        if toast in self._active:
            self._active.remove(toast)
        toast.place_forget()
        toast.destroy()
        self._reflow()
