"""
backend/api_downloads.py — /api/downloads REST endpoints for HOROWA AI
web UI

Reuses gui/download_panel.py's _DownloadJob (resumable, pausable,
threaded HTTP-Range download) but reports progress via socketio
instead of a CTk callback, and exposes pause/resume/cancel over
REST instead of button clicks.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from .download_job import _DownloadJob, _load_installed, _save_installed
from . import api_models
from . import state

router = APIRouter(prefix="/api/downloads", tags=["downloads"])

_jobs = {}          # key -> _DownloadJob
_installed = _load_installed()


def _emit(event, data):
    from . import ws_handlers
    ws_handlers._emit(event, data)


def _on_progress(key, downloaded, total, speed, eta):
    _emit("download_progress", {
        "key": key, "downloaded": downloaded, "total": total,
        "speed": speed, "eta": eta,
        "pct": int(downloaded * 100 / total) if total else 0,
    })


def _on_state(key, job_state, extra=None):
    _emit("download_state", {"key": key, "state": job_state, "extra": extra})
    if job_state == _DownloadJob.DONE:
        job = _jobs.get(key)
        label = job.label if job else key
        if key != "ollama_update":
            _installed.insert(0, {"key": key, "label": label, "path": extra})
            _save_installed(_installed)
        _emit("download_complete", {"key": key, "path": extra})
        if key == "ollama_engine":
            from . import ollama_update
            ollama_update.invalidate_installed_cache()
    elif job_state == _DownloadJob.ERROR:
        if key != "ollama_update":
            _emit("error", {"message": f"Download failed for '{key}': {extra}"})


# ═══════════════════════════════════════════════════════════════
#  JOB MANAGEMENT
# ═══════════════════════════════════════════════════════════════

class AddDownloadRequest(BaseModel):
    key: str
    label: str
    url: str
    dest_dir: str
    extract_zip: bool = True
    final_name: str | None = None


def start_download(key, label, url, dest_dir, extract_zip=True, final_name=None):
    existing = _jobs.get(key)
    if existing and existing.state in (_DownloadJob.RUNNING, _DownloadJob.PAUSED):
        return {"success": False, "error": "Already downloading."}

    job = _DownloadJob(
        key, label, url, dest_dir,
        on_progress=_on_progress, on_state=_on_state,
        extract_zip=extract_zip, final_name=final_name,
    )
    _jobs[key] = job
    return {"success": True, "key": key}


@router.post("")
async def add_download(req: AddDownloadRequest):
    return start_download(
        req.key, req.label, req.url, req.dest_dir,
        extract_zip=req.extract_zip, final_name=req.final_name,
    )


@router.get("")
async def list_downloads():
    active = [
        {
            "key": key, "label": job.label, "state": job.state,
            "downloaded": job.downloaded, "total": job.total, "speed": job.speed,
        }
        for key, job in _jobs.items()
        if job.state in (_DownloadJob.RUNNING, _DownloadJob.PAUSED)
    ]
    return {"active": active, "installed": _installed}


@router.post("/{key}/pause")
async def pause_download(key: str):
    job = _jobs.get(key)
    if not job:
        return {"success": False, "error": "Job not found."}
    job.pause()
    return {"success": True}


@router.post("/{key}/resume")
async def resume_download(key: str):
    job = _jobs.get(key)
    if not job:
        return {"success": False, "error": "Job not found."}
    job.resume()
    return {"success": True}


@router.post("/{key}/cancel")
async def cancel_download(key: str):
    ev = api_models._pull_cancel.get(key)
    if ev:
        ev.set()
        return {"success": True}
    job = _jobs.get(key)
    if not job:
        return {"success": False, "error": "Job not found."}
    job.cancel()
    _jobs.pop(key, None)
    return {"success": True}