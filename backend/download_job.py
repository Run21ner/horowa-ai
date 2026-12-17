"""
backend/download_job.py — headless download job for HOROWA AI web UI

Extracted from the old gui/download_panel.py: same resumable/pausable
HTTP-Range download logic (_DownloadJob) and the installed-state
JSON helpers, minus every tkinter/customtkinter widget. Progress and
state changes are reported via plain callbacks so api_downloads.py
can forward them over socketio instead of a CTk callback.
"""

import os
import time
import json
import threading
import zipfile

from manager import DOWNLOADS_STATE_PATH

STATE_PATH = DOWNLOADS_STATE_PATH


# ── Installed-state persistence ─────────────────────────────

def _load_installed():
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH) as f:
                return json.load(f)
        except Exception:
            pass
    return []


def _save_installed(items):
    try:
        with open(STATE_PATH, "w") as f:
            json.dump(items, f, indent=2)
    except Exception:
        pass


# ── Single download job (threaded, resumable, pausable) ─────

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
        self.error = None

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
                if existing and r.status_code == 200:
                    existing = 0
                    self.downloaded = 0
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
                            try:
                                os.remove(self.part_path)
                            except Exception:
                                pass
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
            self.error = str(e)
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
                        import shutil
                        shutil.rmtree(dst)
                    os.rename(src, dst)
                final_path = os.path.join(self.dest_dir, self.final_name or top)
            elif self.final_name:
                dst = os.path.join(self.dest_dir, self.final_name)
                os.replace(self.part_path, dst)
                final_path = dst
        except Exception as e:
            self.state = self.ERROR
            self.error = str(e)
            self.on_state(self.key, self.state, str(e))
            return
        self.state = self.DONE
        self.on_state(self.key, self.state, final_path)
