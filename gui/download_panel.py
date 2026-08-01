"""
downloads_panel.py — HOROWA AI unified download manager (Part 11)

Popover panel showing all active downloads as progress cards
(bar, speed, ETA, pause/resume/cancel), with completed items
sliding into a persistent "Installed" list below.

Usage:
    dl = DownloadsPanel(master)
    dl.add_download(
        key="vosk_model",
        label="Vosk Speech Model",
        url=VOSK_MODEL_URL,
        dest_dir="horowa_engine",
        on_complete=lambda path: ...,
    )
    dl.show()   # or dl.toggle()

Requires `requests` (already a project dependency). Pause/resume is
implemented via HTTP Range requests against a `.part` temp file, so
the remote server must support Range (GitHub releases, most CDNs do).
"""

import os
import io
import time
import json
import threading
import zipfile
import tkinter as tk
import customtkinter as ctk

import design_tokens as dt
from manager import BASE_DIR

BG      = dt.BG
PANEL   = dt.SURFACE
CARD    = dt.SURFACE_2
CARD3   = dt.SURFACE_3
BORDER  = dt.BORDER
BORDER2 = dt.BORDER_2
CYAN    = dt.ACCENT
GREEN   = dt.GREEN
ORANGE  = dt.ORANGE
RED     = dt.RED
DIM     = dt.TEXT_MED
DIM2    = dt.TEXT_LOW
UI_FONT = dt.FONT_UI

STATE_PATH = os.path.join(BASE_DIR, "downloads_installed.json")


# ── Helpers ──────────────────────────────────────────────────

def _fmt_size(n):
    if n <= 0: return "0 MB"
    mb = n / (1024 * 1024)
    return f"{mb/1024:.1f} GB" if mb >= 1024 else f"{mb:.1f} MB"

def _fmt_speed(bps):
    if bps <= 0: return "--"
    mb = bps / (1024 * 1024)
    return f"{mb:.1f} MB/s" if mb >= 1 else f"{bps/1024:.0f} KB/s"

def _fmt_eta(seconds):
    if seconds <= 0 or seconds == float("inf"): return "--"
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s}s" if m else f"{s}s"

def _load_installed():
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH) as f: return json.load(f)
        except Exception: pass
    return []

def _save_installed(items):
    try:
        with open(STATE_PATH, "w") as f: json.dump(items, f, indent=2)
    except Exception: pass


# ── Single download job (threaded, resumable, pausable) ───────

class _DownloadJob:
    PAUSED, RUNNING, DONE, ERROR, CANCELLED = "paused", "running", "done", "error", "cancelled"

    def __init__(self, key, label, url, dest_dir, on_progress, on_state,
                 extract_zip=True, final_name=None):
        self.key, self.label, self.url = key, label, url
        self.dest_dir = dest_dir
        self.extract_zip = extract_zip
        self.final_name = final_name
        self.on_progress = on_progress
        self.on_state = on_state
        self.state = self.RUNNING
        self._pause_evt = threading.Event()
        self._pause_evt.set()          # set = not paused
        self._cancel_evt = threading.Event()
        self.downloaded = 0
        self.total = 0
        self._last_t = time.time()
        self._last_bytes = 0
        self.speed = 0.0

        os.makedirs(dest_dir, exist_ok=True)
        self.part_path = os.path.join(dest_dir, f"_{key}.part")
        threading.Thread(target=self._run, daemon=True).start()

    def pause(self):
        self._pause_evt.clear()
        self.state = self.PAUSED
        self.on_state(self.key, self.state)

    def resume(self):
        self._pause_evt.set()
        self.state = self.RUNNING
        self.on_state(self.key, self.state)

    def cancel(self):
        self._cancel_evt.set()
        self._pause_evt.set()
        self.state = self.CANCELLED
        self.on_state(self.key, self.state)

    def _run(self):
        import requests
        try:
            existing = os.path.getsize(self.part_path) if os.path.exists(self.part_path) else 0
            self.downloaded = existing
            headers = {"Range": f"bytes={existing}-"} if existing else {}
            with requests.get(self.url, headers=headers, stream=True, timeout=20) as r:
                if r.status_code not in (200, 206):
                    raise Exception(f"HTTP {r.status_code}")
                total_hdr = r.headers.get("Content-Range")
                if total_hdr and "/" in total_hdr:
                    self.total = int(total_hdr.split("/")[-1])
                else:
                    self.total = existing + int(r.headers.get("Content-Length", 0))

                mode = "ab" if existing else "wb"
                with open(self.part_path, mode) as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if self._cancel_evt.is_set():
                            f.close()
                            try: os.remove(self.part_path)
                            except Exception: pass
                            return
                        self._pause_evt.wait()   # blocks while paused
                        if not chunk:
                            continue
                        f.write(chunk)
                        self.downloaded += len(chunk)
                        self._tick()

            self._finish()
        except Exception as e:
            self.state = self.ERROR
            self.on_state(self.key, self.state, str(e))

    def _tick(self):
        now = time.time()
        dt_ = now - self._last_t
        if dt_ >= 0.4:
            self.speed = (self.downloaded - self._last_bytes) / dt_
            self._last_t, self._last_bytes = now, self.downloaded
        eta = (self.total - self.downloaded) / self.speed if self.speed > 0 else -1
        self.on_progress(self.key, self.downloaded, self.total, self.speed, eta)

    def _finish(self):
        final_path = self.part_path
        try:
            if self.extract_zip and self.part_path.endswith(".part"):
                with zipfile.ZipFile(self.part_path, "r") as z:
                    names = z.namelist()
                    top = names[0].split("/")[0] if names else ""
                    z.extractall(self.dest_dir)
                os.remove(self.part_path)
                if self.final_name and top and top != self.final_name:
                    src = os.path.join(self.dest_dir, top)
                    dst = os.path.join(self.dest_dir, self.final_name)
                    if os.path.isdir(dst):
                        import shutil; shutil.rmtree(dst)
                    os.rename(src, dst)
                final_path = os.path.join(self.dest_dir, self.final_name or top)
            elif self.final_name:
                dst = os.path.join(self.dest_dir, self.final_name)
                os.replace(self.part_path, dst)
                final_path = dst
        except Exception as e:
            self.state = self.ERROR
            self.on_state(self.key, self.state, str(e))
            return
        self.state = self.DONE
        self.on_state(self.key, self.state, final_path)


# ── Progress card widget ────────────────────────────────────

class _DownloadCard(ctk.CTkFrame):
    def __init__(self, parent, key, label, on_pause, on_resume, on_cancel):
        super().__init__(parent, fg_color=CARD, corner_radius=12,
                          border_width=1, border_color=BORDER2)
        self.key = key
        self._on_pause, self._on_resume, self._on_cancel = on_pause, on_resume, on_cancel
        self._paused = False

        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=10)

        top = ctk.CTkFrame(inner, fg_color="transparent")
        top.pack(fill="x")
        self._lbl = ctk.CTkLabel(top, text=label, font=(UI_FONT, 12, "bold"),
                                  text_color=CYAN, anchor="w")
        self._lbl.pack(side="left", fill="x", expand=True)
        self._pct_lbl = ctk.CTkLabel(top, text="0%", font=(UI_FONT, 11), text_color=DIM)
        self._pct_lbl.pack(side="right")

        self._bar = ctk.CTkProgressBar(inner, progress_color=CYAN, fg_color=BORDER,
                                        height=6, corner_radius=3)
        self._bar.set(0)
        self._bar.pack(fill="x", pady=(8, 6))

        meta = ctk.CTkFrame(inner, fg_color="transparent")
        meta.pack(fill="x")
        self._meta_lbl = ctk.CTkLabel(meta, text="Starting…", font=(UI_FONT, 10), text_color=DIM2)
        self._meta_lbl.pack(side="left")

        btns = ctk.CTkFrame(inner, fg_color="transparent")
        btns.pack(fill="x", pady=(8, 0))
        self._pause_btn = ctk.CTkButton(
            btns, text="⏸ Pause", width=80, height=26, font=(UI_FONT, 10, "bold"),
            corner_radius=6, fg_color=CARD3, text_color=DIM, hover_color=BORDER2,
            command=self._toggle_pause)
        self._pause_btn.pack(side="left", padx=(0, 6))
        self._cancel_btn = ctk.CTkButton(
            btns, text="✕ Cancel", width=80, height=26, font=(UI_FONT, 10, "bold"),
            corner_radius=6, fg_color="transparent", text_color=RED,
            border_width=1, border_color=RED, hover_color=CARD3,
            command=lambda: self._on_cancel(self.key))
        self._cancel_btn.pack(side="left")

    def _toggle_pause(self):
        if self._paused:
            self._paused = False
            self._pause_btn.configure(text="⏸ Pause")
            self._on_resume(self.key)
        else:
            self._paused = True
            self._pause_btn.configure(text="▶ Resume")
            self._on_pause(self.key)

    def update_progress(self, downloaded, total, speed, eta):
        pct = (downloaded / total) if total else 0
        self._bar.set(min(1.0, pct))
        self._pct_lbl.configure(text=f"{pct*100:.0f}%")
        self._meta_lbl.configure(
            text=f"{_fmt_size(downloaded)} / {_fmt_size(total)}  ·  {_fmt_speed(speed)}  ·  ETA {_fmt_eta(eta)}")

    def set_state(self, state, extra=None):
        if state == _DownloadJob.ERROR:
            self._meta_lbl.configure(text=f"Error: {(extra or '')[:60]}", text_color=RED)
            self._pause_btn.configure(state="disabled")
        elif state == _DownloadJob.CANCELLED:
            self._meta_lbl.configure(text="Cancelled.", text_color=ORANGE)
            self._pause_btn.configure(state="disabled")
        elif state == _DownloadJob.DONE:
            self._bar.set(1.0)
            self._pct_lbl.configure(text="100%", text_color=GREEN)
            self._meta_lbl.configure(text="✓ Complete — installing…", text_color=GREEN)
            self._pause_btn.configure(state="disabled")
            self._cancel_btn.configure(state="disabled")


# ── Installed row ────────────────────────────────────────────

class _InstalledRow(ctk.CTkFrame):
    def __init__(self, parent, label, path):
        super().__init__(parent, fg_color="transparent", height=32)
        ctk.CTkLabel(self, text="✓", font=(UI_FONT, 12, "bold"),
                     text_color=GREEN, width=20).pack(side="left")
        ctk.CTkLabel(self, text=label, font=(UI_FONT, 11), text_color=DIM,
                     anchor="w").pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(self, text="Installed", font=(UI_FONT, 9), text_color=DIM2
                     ).pack(side="right")


# ── Main popover panel ──────────────────────────────────────

class DownloadsPanel(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self._master_ref = master
        self.title("")
        self.overrideredirect(True)
        self.configure(fg_color=PANEL)
        self.attributes("-topmost", True)
        self.geometry("360x460")
        self.withdraw()
        self.bind("<FocusOut>", lambda e: self.hide())

        self._jobs = {}       # key -> _DownloadJob
        self._cards = {}      # key -> _DownloadCard
        self._installed = _load_installed()

        self._build()

    def _build(self):
        hdr = ctk.CTkFrame(self, fg_color=CARD, corner_radius=0, height=40)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        ctk.CTkLabel(hdr, text="  ⬇  Downloads", font=(UI_FONT, 12, "bold"),
                     text_color="#fff", anchor="w").pack(side="left", padx=4)

        self._scroll = ctk.CTkScrollableFrame(self, fg_color="transparent",
                                               scrollbar_button_color=BORDER)
        self._scroll.pack(fill="both", expand=True, padx=10, pady=(10, 4))

        self._active_host = ctk.CTkFrame(self._scroll, fg_color="transparent")
        self._active_host.pack(fill="x")
        self._empty_lbl = ctk.CTkLabel(self._active_host, text="No active downloads.",
                                        font=(UI_FONT, 11), text_color=DIM2)
        self._empty_lbl.pack(pady=16)

        ctk.CTkLabel(self._scroll, text="Installed", font=(UI_FONT, 10, "bold"),
                     text_color=DIM2, anchor="w").pack(fill="x", pady=(10, 4))
        self._installed_host = ctk.CTkFrame(self._scroll, fg_color="transparent")
        self._installed_host.pack(fill="x")
        self._render_installed()

    # ── Public API ────────────────────────────────────────

    def add_download(self, key, label, url, dest_dir, extract_zip=True,
                      final_name=None, on_complete=None):
        if key in self._jobs and self._jobs[key].state == _DownloadJob.RUNNING:
            return
        self._empty_lbl.pack_forget()
        card = _DownloadCard(self._active_host, key, label,
                              on_pause=self._pause, on_resume=self._resume,
                              on_cancel=self._cancel)
        card.pack(fill="x", pady=5)
        self._cards[key] = card
        self._on_complete_cbs = getattr(self, "_on_complete_cbs", {})
        self._on_complete_cbs[key] = on_complete
        job = _DownloadJob(
            key, label, url, dest_dir,
            on_progress=self._progress_cb, on_state=self._state_cb,
            extract_zip=extract_zip, final_name=final_name)
        self._jobs[key] = job
        self.show()

    def show(self):
        self.deiconify(); self.lift()
        try:
            mx = self._master_ref.winfo_rootx() + self._master_ref.winfo_width() - 380
            my = self._master_ref.winfo_rooty() + 60
            self.geometry(f"+{mx}+{my}")
        except Exception:
            pass
        self.attributes("-topmost", True)
        self.focus_force()

    def hide(self):
        try: self.withdraw()
        except Exception: pass

    def toggle(self):
        if self.state() == "withdrawn":
            self.show()
        else:
            self.hide()

    # ── Callbacks (called from worker thread → marshal via after) ──

    def _progress_cb(self, key, downloaded, total, speed, eta):
        self.after(0, lambda: self._cards[key].update_progress(downloaded, total, speed, eta)
                   if key in self._cards else None)

    def _state_cb(self, key, state, extra=None):
        self.after(0, lambda: self._handle_state(key, state, extra))

    def _handle_state(self, key, state, extra):
        card = self._cards.get(key)
        if not card:
            return
        card.set_state(state, extra)
        if state == _DownloadJob.DONE:
            label = card._lbl.cget("text")
            self.after(900, lambda: self._promote_to_installed(key, label, extra))
        elif state == _DownloadJob.ERROR:
            toasts = getattr(self._master_ref, "toasts", None)
            if toasts:
                toasts.show("error", "Download failed", str(extra)[:80] if extra else None)

    def _promote_to_installed(self, key, label, path):
        card = self._cards.pop(key, None)
        if card:
            card.destroy()
        if not self._cards:
            self._empty_lbl.pack(pady=16)
        self._installed.insert(0, {"key": key, "label": label, "path": path})
        _save_installed(self._installed)
        self._render_installed()
        toasts = getattr(self._master_ref, "toasts", None)
        if toasts:
            toasts.show("success", f"{label} installed", "Ready to use.")
        cb = getattr(self, "_on_complete_cbs", {}).get(key)
        if cb:
            try: cb(path)
            except Exception: pass

    def _render_installed(self):
        for w in self._installed_host.winfo_children():
            w.destroy()
        if not self._installed:
            ctk.CTkLabel(self._installed_host, text="Nothing installed yet.",
                         font=(UI_FONT, 10), text_color=DIM2).pack(pady=6)
            return
        for item in self._installed[:20]:
            row = _InstalledRow(self._installed_host, item["label"], item.get("path", ""))
            row.pack(fill="x", pady=2)

    def _pause(self, key):
        job = self._jobs.get(key)
        if job: job.pause()

    def _resume(self, key):
        job = self._jobs.get(key)
        if job: job.resume()

    def _cancel(self, key):
        job = self._jobs.get(key)
        if job: job.cancel()
        self.after(400, lambda: self._remove_card(key))

    def _remove_card(self, key):
        card = self._cards.pop(key, None)
        if card: card.destroy()
        if not self._cards:
            self._empty_lbl.pack(pady=16)