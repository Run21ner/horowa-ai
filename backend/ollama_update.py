"""Version checks and transactional updates for the portable Ollama engine."""

import hashlib
import logging
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath
from urllib.parse import urlsplit

import requests
from packaging.version import InvalidVersion, Version

import ollama_proc
from manager import (
    ENGINE_DIR,
    ENGINE_PATH,
    OLLAMA_BACKUP_DIR,
    OLLAMA_DATA_DIR,
    OLLAMA_UPDATE_ZIP,
    VOSK_MODEL_DIR,
    load_config,
    save_config,
)
_PROTECTED_TOP_LEVEL = {
    os.path.basename(OLLAMA_DATA_DIR).lower(),
    os.path.basename(VOSK_MODEL_DIR).lower(),
    os.path.basename(OLLAMA_BACKUP_DIR).lower(),
}
from . import state

GITHUB_RELEASE_URL = "https://api.github.com/repos/ollama/ollama/releases/latest"
UPDATE_INTERVAL_SECONDS = 24 * 60 * 60
FORCED_CHECK_MIN_INTERVAL_SECONDS = 15 * 60
DOWNLOAD_KEY = "ollama_update"
_VERSION_RE = re.compile(
    r"(?<![\w.])v?(\d+\.\d+(?:\.\d+)?(?:[-+][0-9A-Za-z.-]+)?)",
    re.IGNORECASE,
)
_check_lock = threading.Lock()
_checker_lock = threading.Lock()
_checker_thread = None
_checker_stop = threading.Event()
_checker_wakeup = threading.Event()
_installed_cache = None
_installed_cache_at = 0.0
INSTALLED_CACHE_SECONDS = 60
_logger = logging.getLogger(__name__)


def _parse_version(value):
    if not isinstance(value, str):
        return None
    match = _VERSION_RE.search(value.strip())
    if not match:
        return None
    try:
        return Version(match.group(1))
    except InvalidVersion:
        return None


def _version_text(value):
    parsed = _parse_version(value)
    return str(parsed) if parsed is not None else None


def _version_from_executable(executable):
    if not executable:
        return None
    try:
        result = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return _version_text(f"{result.stdout}\n{result.stderr}")


def _ollama_url():
    return load_config().get("ollama_url", "http://127.0.0.1:11434").rstrip("/")


def _version_from_server(url, timeout=5):
    try:
        response = requests.get(f"{url}/api/version", timeout=timeout)
        response.raise_for_status()
        return _version_text(response.json().get("version"))
    except (requests.RequestException, ValueError, AttributeError):
        return None


def detect_installed_version():
    portable = os.path.isfile(ENGINE_PATH)
    if portable:
        portable_version = _version_from_executable(ENGINE_PATH)
        if ollama_proc.is_running():
            server_version = _version_from_server(_ollama_url(), timeout=2)
            if server_version and portable_version and server_version != portable_version:
                return server_version, True
            return portable_version or server_version, False

        system_executable = shutil.which("ollama")
        if (
            system_executable
            and os.path.normcase(os.path.abspath(system_executable))
            != os.path.normcase(os.path.abspath(ENGINE_PATH))
        ):
            system_version = _version_from_executable(system_executable)
            if system_version:
                return system_version, True
        server_version = _version_from_server(_ollama_url())
        if server_version:
            return server_version, True
        return portable_version, False

    version = _version_from_executable(shutil.which("ollama"))
    if version is None:
        version = _version_from_server(_ollama_url())
    return version, bool(version)


def invalidate_installed_cache():
    global _installed_cache, _installed_cache_at
    with _check_lock:
        _installed_cache = None
        _installed_cache_at = 0.0


def _cached_installed_version(force=False):
    global _installed_cache, _installed_cache_at
    if (
        not force
        and _installed_cache is not None
        and time.monotonic() - _installed_cache_at < INSTALLED_CACHE_SECONDS
    ):
        return _installed_cache
    _installed_cache = detect_installed_version()
    _installed_cache_at = time.monotonic()
    return _installed_cache


def _valid_asset_url(url):
    if not isinstance(url, str):
        return False
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and (
        host == "github.com"
        or host.endswith(".githubusercontent.com")
    )


def _checksum_from_asset(asset, target_name):
    url = asset.get("browser_download_url")
    if not _valid_asset_url(url):
        return None
    try:
        response = requests.get(url, timeout=8)
        response.raise_for_status()
    except requests.RequestException:
        return None

    text = response.text[:65536]
    target_match = re.search(
        rf"(?im)^\s*([0-9a-f]{{64}})\s+[* ]?{re.escape(target_name)}\s*$",
        text,
    )
    if target_match:
        return target_match.group(1).lower()
    if asset.get("name", "").lower() == f"{target_name}.sha256":
        match = re.search(r"\b([0-9a-f]{64})\b", text, re.IGNORECASE)
        return match.group(1).lower() if match else None
    return None


def _fetch_latest_release():
    try:
        response = requests.get(
            GITHUB_RELEASE_URL,
            headers={"Accept": "application/vnd.github+json", "User-Agent": "HOROWA-AI"},
            timeout=8,
        )
        response.raise_for_status()
        release = response.json()
    except (requests.RequestException, ValueError):
        return None
    if not isinstance(release, dict):
        return None

    tag_name = release.get("tag_name")
    if not isinstance(tag_name, str):
        return None
    version = _version_text(tag_name.lstrip("vV"))
    parsed_version = _parse_version(version)
    if (
        release.get("prerelease")
        or not parsed_version
        or parsed_version.is_prerelease
        or parsed_version.is_devrelease
    ):
        return None

    target_name = "ollama-windows-amd64.zip"
    assets = release.get("assets") or []
    asset = next((item for item in assets if item.get("name") == target_name), None)
    if not asset:
        return None
    download_url = asset.get("browser_download_url")
    if not _valid_asset_url(download_url):
        return None

    digest = asset.get("digest")
    sha256 = None
    if isinstance(digest, str) and digest.lower().startswith("sha256:"):
        candidate = digest.split(":", 1)[1].lower()
        if re.fullmatch(r"[0-9a-f]{64}", candidate):
            sha256 = candidate
    if sha256 is None:
        checksum_asset = next(
            (
                item for item in assets
                if item.get("name", "").lower() in {
                    f"{target_name}.sha256",
                    "sha256sums.txt",
                    "checksums.txt",
                }
            ),
            None,
        )
        if checksum_asset:
            sha256 = _checksum_from_asset(checksum_asset, target_name)

    size = asset.get("size")
    return {
        "version": str(parsed_version),
        "notes": str(release.get("body") or ""),
        "download_url": download_url,
        "size": size if isinstance(size, int) and size > 0 else None,
        "sha256": sha256,
    }


def _parse_timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


def _check_due(cfg, now):
    last_check = _parse_timestamp(cfg.get("ollama_last_check"))
    return last_check is None or now - last_check >= timedelta(seconds=UPDATE_INTERVAL_SECONDS)


def _is_snoozed(cfg, now):
    until = _parse_timestamp(cfg.get("ollama_update_snoozed_until"))
    return until is not None and until > now


def get_update_status(force=False, emit_event=False):
    with _check_lock:
        now = datetime.now(timezone.utc)
        cfg = load_config()
        installed, managed_externally = _cached_installed_version(force=force)
        changed = False
        portable_installed = os.path.isfile(ENGINE_PATH)

        if installed and cfg.get("ollama_installed_version") != installed:
            cfg["ollama_installed_version"] = installed
            changed = True
        elif portable_installed and cfg.get("ollama_installed_version"):
            installed = _version_text(cfg["ollama_installed_version"])
        elif not portable_installed and "ollama_installed_version" in cfg:
            cfg.pop("ollama_installed_version")
            changed = True

        last_check = _parse_timestamp(cfg.get("ollama_last_check"))
        forced_check_due = (
            force
            and (
                last_check is None
                or now - last_check >= timedelta(seconds=FORCED_CHECK_MIN_INTERVAL_SECONDS)
            )
        )
        if forced_check_due or _check_due(cfg, now):
            latest = _fetch_latest_release()
            cfg["ollama_last_check"] = now.isoformat()
            changed = True
            if latest:
                cfg["ollama_latest_release"] = latest

        if changed:
            save_config(cfg)

        release = cfg.get("ollama_latest_release")
        if not isinstance(release, dict):
            release = {}
        installed_version = installed
        latest_version = _version_text(release.get("version"))
        installed_parsed = _parse_version(installed_version)
        latest_parsed = _parse_version(latest_version)
        update_available = bool(
            installed_parsed is not None
            and latest_parsed is not None
            and latest_parsed > installed_parsed
        )
        skipped = bool(
            latest_version
            and _version_text(cfg.get("ollama_skipped_version")) == latest_version
        )
        snoozed = _is_snoozed(cfg, now)
        payload = {
            "installed": installed_version,
            "latest": latest_version,
            "update_available": update_available,
            "notes": str(release.get("notes") or ""),
            "download_url": release.get("download_url"),
            "skipped": skipped,
            "managed_externally": managed_externally,
            "snoozed": snoozed,
            "portable_installed": portable_installed,
            "install_available": bool(
                latest_version and not portable_installed and not managed_externally
            ),
        }

    if emit_event and payload["update_available"] and not payload["skipped"] and not payload["snoozed"]:
        _emit("ollama_update_available", payload)
    return payload


def skip_version(version=None):
    cfg = load_config()
    release = cfg.get("ollama_latest_release") or {}
    version_text = _version_text(version) or _version_text(release.get("version"))
    if not version_text:
        return {"success": False, "error": "No valid Ollama version is available to skip."}
    cfg["ollama_skipped_version"] = version_text
    save_config(cfg)
    return {"success": True, "skipped": version_text}


def snooze_update():
    until = datetime.now(timezone.utc) + timedelta(seconds=UPDATE_INTERVAL_SECONDS)
    cfg = load_config()
    cfg["ollama_update_snoozed_until"] = until.isoformat()
    save_config(cfg)
    _checker_wakeup.set()
    return {"success": True, "snoozed_until": until.isoformat()}


def start_update_checker():
    global _checker_thread
    with _checker_lock:
        if _checker_thread and _checker_thread.is_alive():
            return _checker_thread
        _checker_stop.clear()
        _checker_thread = threading.Thread(
            target=_checker_loop,
            name="ollama-update-checker",
            daemon=True,
        )
        _checker_thread.start()
        return _checker_thread


def _checker_loop():
    while not _checker_stop.is_set():
        try:
            get_update_status(emit_event=True)
        except (OSError, ValueError):
            _logger.exception("Could not check for Ollama updates.")
        cfg = load_config()
        now = datetime.now(timezone.utc)
        last_check = _parse_timestamp(cfg.get("ollama_last_check"))
        snoozed_until = _parse_timestamp(cfg.get("ollama_update_snoozed_until"))
        due_times = []
        if last_check is None:
            due_times.append(now + timedelta(seconds=UPDATE_INTERVAL_SECONDS))
        else:
            due_times.append(last_check + timedelta(seconds=UPDATE_INTERVAL_SECONDS))
        if snoozed_until and snoozed_until > now:
            due_times.append(snoozed_until)
        wait_seconds = max(0, (min(due_times) - now).total_seconds())
        if _checker_wakeup.wait(wait_seconds):
            _checker_wakeup.clear()
            continue
        if _checker_stop.is_set():
            return


def _emit_state(step, version, message=None):
    payload = {"state": step, "version": version}
    if message:
        payload["message"] = message
    _emit("ollama_update_state", payload)


def start_install():
    status = get_update_status()
    if status["managed_externally"]:
        return False, "Ollama is managed externally and cannot be updated by HOROWA AI."
    if not os.path.isfile(ENGINE_PATH):
        return False, "The portable Ollama engine is not installed. Use the Ollama download action instead."
    if not status["update_available"] or not status["latest"]:
        return False, "No Ollama update is currently available."

    cfg = load_config()
    release = cfg.get("ollama_latest_release")
    if not isinstance(release, dict) or not _valid_asset_url(release.get("download_url")):
        return False, "The Ollama release download information is unavailable."
    accepted, error = state.begin_ollama_update()
    if not accepted:
        return False, error

    try:
        thread = threading.Thread(
            target=_install_worker,
            args=(dict(release), status["installed"]),
            name="ollama-update-installer",
            daemon=True,
        )
        thread.start()
    except RuntimeError as error:
        state.end_ollama_update()
        return False, f"Could not start the Ollama updater: {error}"
    return True, ""


def _wait_for_download(job, timeout=4 * 60 * 60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if job.state == job.DONE:
            return
        if job.state == job.ERROR:
            raise RuntimeError(f"Ollama download failed: {job.error or 'unknown error'}")
        if job.state == job.CANCELLED:
            raise RuntimeError("Ollama update download was cancelled.")
        time.sleep(0.1)
    job.cancel()
    raise TimeoutError("Ollama update download timed out.")


def _download_release(release):
    from . import api_downloads

    result = api_downloads.start_download(
        DOWNLOAD_KEY,
        "Ollama engine update",
        release["download_url"],
        ENGINE_DIR,
        extract_zip=False,
        final_name=os.path.basename(OLLAMA_UPDATE_ZIP),
    )
    if not result.get("success"):
        raise RuntimeError(result.get("error") or "An Ollama update download is already active.")

    job = api_downloads._jobs.get(DOWNLOAD_KEY)
    if job is None:
        raise RuntimeError("The Ollama update download could not be registered.")
    try:
        _wait_for_download(job)

        if not os.path.isfile(OLLAMA_UPDATE_ZIP):
            raise RuntimeError("The Ollama update archive was not created.")
        actual_size = os.path.getsize(OLLAMA_UPDATE_ZIP)
        if actual_size <= 0 or actual_size != job.downloaded:
            raise RuntimeError("The Ollama update archive size does not match the downloaded data.")
        expected_size = release.get("size")
        if expected_size and actual_size != expected_size:
            raise RuntimeError(
                f"The Ollama update archive size is invalid (expected {expected_size} bytes, got {actual_size})."
            )
        expected_hash = release.get("sha256")
        if expected_hash:
            hasher = hashlib.sha256()
            with open(OLLAMA_UPDATE_ZIP, "rb") as archive:
                for block in iter(lambda: archive.read(1024 * 1024), b""):
                    hasher.update(block)
            if hasher.hexdigest().lower() != expected_hash.lower():
                raise RuntimeError("The Ollama update archive SHA256 verification failed.")
        return OLLAMA_UPDATE_ZIP
    except Exception as error:
        try:
            if os.path.isfile(OLLAMA_UPDATE_ZIP):
                os.remove(OLLAMA_UPDATE_ZIP)
        except OSError as cleanup_error:
            raise RuntimeError(
                f"{error} The invalid update archive could not be removed: {cleanup_error}"
            ) from error
        raise


def _normalized_zip_entries(zip_file, stage_dir):
    infos = zip_file.infolist()
    if not infos or zip_file.testzip() is not None:
        raise RuntimeError("The Ollama update archive is empty or corrupted.")
    total_size = sum(info.file_size for info in infos)
    if total_size > 8 * 1024 * 1024 * 1024:
        raise RuntimeError("The Ollama update archive expands beyond the safety limit.")

    paths = []
    for info in infos:
        raw_name = info.filename.replace("\\", "/")
        if raw_name.startswith("/") or re.match(r"^[A-Za-z]:", raw_name):
            raise RuntimeError("The Ollama update archive contains an unsafe absolute path.")
        parts = [part for part in raw_name.split("/") if part]
        if not parts or any(part in {".", ".."} for part in parts):
            raise RuntimeError("The Ollama update archive contains an unsafe path.")
        if stat.S_ISLNK(info.external_attr >> 16):
            raise RuntimeError("The Ollama update archive contains an unsupported symbolic link.")
        paths.append((info, parts))

    exe_paths = [parts for _, parts in paths if parts[-1].lower() == "ollama.exe"]
    prefix = ""
    if not any(len(parts) == 1 and parts[0].lower() == "ollama.exe" for parts in exe_paths):
        roots = {parts[0] for _, parts in paths}
        if len(roots) == 1:
            root = next(iter(roots))
            if any(
                len(parts) == 2
                and parts[0] == root
                and parts[1].lower() == "ollama.exe"
                for _, parts in paths
            ):
                prefix = root

    extracted = set()
    for info, original_parts in paths:
        parts = original_parts[1:] if prefix and original_parts[0] == prefix else original_parts
        if not parts:
            continue
        if parts[0].lower() in _PROTECTED_TOP_LEVEL:
            raise RuntimeError("The Ollama update archive targets protected HOROWA data.")
        if parts[0].lower() in {
            "_ollama_engine.part",
            "_ollama_tmp.zip",
            "_ollama_update.zip",
            "_ollama_update.part",
        }:
            raise RuntimeError("The Ollama update archive contains a reserved HOROWA file.")

        relative = PurePosixPath(*parts)
        target = os.path.abspath(os.path.join(stage_dir, *relative.parts))
        if os.path.commonpath((os.path.abspath(stage_dir), target)) != os.path.abspath(stage_dir):
            raise RuntimeError("The Ollama update archive contains a path outside the staging folder.")
        normalized = os.path.normcase(target)
        if normalized in extracted:
            raise RuntimeError("The Ollama update archive contains duplicate paths.")
        extracted.add(normalized)

        if info.is_dir() or info.filename.endswith(("/", "\\")):
            os.makedirs(target, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with zip_file.open(info, "r") as source, open(target, "wb") as destination:
            shutil.copyfileobj(source, destination, length=1024 * 1024)

    if not os.path.isfile(os.path.join(stage_dir, "ollama.exe")):
        candidates = [
            os.path.join(stage_dir, name)
            for name in os.listdir(stage_dir)
            if name.lower() == "ollama.exe"
        ]
        if len(candidates) != 1:
            raise RuntimeError("The Ollama update archive does not contain ollama.exe.")
        os.replace(candidates[0], os.path.join(stage_dir, "ollama.exe"))

    return os.listdir(stage_dir)


def _remove_runtime_path(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.remove(path)


def _wait_for_version(expected_version, process, timeout=20):
    url = _ollama_url()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError("The updated Ollama process exited unexpectedly.")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        actual = _version_from_server(url, timeout=min(2, remaining))
        if actual and _parse_version(actual) == _parse_version(expected_version):
            return actual
        time.sleep(0.5)
    raise TimeoutError("Ollama did not report the expected version within 20 seconds.")


def _rollback(backup_dir, moved, installed, stopped, old_version):
    if stopped:
        ollama_proc.stop()
    for name in reversed(installed):
        _remove_runtime_path(os.path.join(ENGINE_DIR, name))
    for name in reversed(moved):
        backup_path = os.path.join(backup_dir, name)
        if os.path.lexists(backup_path):
            os.replace(backup_path, os.path.join(ENGINE_DIR, name))
    if stopped:
        process = ollama_proc.start()
        if process is None:
            raise RuntimeError("The previous Ollama engine could not be restarted.")
        if old_version:
            _wait_for_version(old_version, process)


def _install_worker(release, old_version):
    global _installed_cache, _installed_cache_at
    stage_dir = None
    backup_dir = None
    moved = []
    installed = []
    stopped = False
    version = release.get("version")
    archive_path = None
    try:
        _emit_state("downloading", version, "Downloading the verified Ollama release.")
        archive_path = _download_release(release)

        stage_dir = tempfile.mkdtemp(prefix="_ollama_stage_", dir=ENGINE_DIR)
        with zipfile.ZipFile(archive_path, "r") as archive:
            runtime_entries = _normalized_zip_entries(archive, stage_dir)
        if not runtime_entries or "ollama.exe" not in {name.lower() for name in runtime_entries}:
            raise RuntimeError("The staged Ollama update is incomplete.")

        _emit_state("installing", version, "Backing up the current engine and installing the update.")
        os.makedirs(OLLAMA_BACKUP_DIR, exist_ok=True)
        backup_dir = tempfile.mkdtemp(prefix="update-", dir=OLLAMA_BACKUP_DIR)

        stopped = True
        ollama_proc.stop()
        for name in runtime_entries:
            if name.lower() in _PROTECTED_TOP_LEVEL:
                raise RuntimeError("Refusing to replace protected HOROWA data.")
            current_path = os.path.join(ENGINE_DIR, name)
            if os.path.lexists(current_path):
                os.replace(current_path, os.path.join(backup_dir, name))
                moved.append(name)

        for name in runtime_entries:
            staged_path = os.path.join(stage_dir, name)
            target_path = os.path.join(ENGINE_DIR, name)
            os.replace(staged_path, target_path)
            installed.append(name)

        _emit_state("restarting", version, "Restarting Ollama and verifying the installed version.")
        process = ollama_proc.start()
        if process is None:
            raise RuntimeError("The updated Ollama engine could not be started.")
        installed_version = _wait_for_version(version, process)

        cfg = load_config()
        cfg["ollama_installed_version"] = installed_version
        save_config(cfg)
        with _check_lock:
            _installed_cache = (installed_version, False)
            _installed_cache_at = time.monotonic()

        cleanup_warning = None
        try:
            shutil.rmtree(backup_dir)
            if not os.listdir(OLLAMA_BACKUP_DIR):
                os.rmdir(OLLAMA_BACKUP_DIR)
        except OSError as cleanup_error:
            cleanup_warning = f" The verified backup could not be removed: {cleanup_error}"
        try:
            os.remove(archive_path)
        except OSError as cleanup_error:
            cleanup_warning = (cleanup_warning or "") + f" The update archive could not be removed: {cleanup_error}"
        _emit_state("done", installed_version, "Ollama was updated successfully." + (cleanup_warning or ""))
    except Exception as error:
        rollback_error = None
        rollback_succeeded = False
        if backup_dir and (moved or installed or stopped):
            try:
                _rollback(backup_dir, moved, installed, stopped, old_version)
                rollback_succeeded = True
            except Exception as restore_error:
                rollback_error = str(restore_error)
        if backup_dir and rollback_succeeded:
            try:
                shutil.rmtree(backup_dir)
                if not os.listdir(OLLAMA_BACKUP_DIR):
                    os.rmdir(OLLAMA_BACKUP_DIR)
            except OSError as cleanup_error:
                rollback_error = (
                    f"{rollback_error} Could not remove the restored backup: {cleanup_error}"
                    if rollback_error
                    else f"Could not remove the restored backup: {cleanup_error}"
                )
        message = str(error)
        if rollback_error:
            message = f"{message} Rollback failed: {rollback_error}"
        _emit_state("error", version, message)
    finally:
        if stage_dir and os.path.isdir(stage_dir):
            try:
                shutil.rmtree(stage_dir)
            except OSError as cleanup_error:
                _emit("error", {"message": f"Could not remove Ollama update staging files: {cleanup_error}"})
        if archive_path and os.path.isfile(archive_path):
            try:
                os.remove(archive_path)
            except OSError as cleanup_error:
                _emit("error", {"message": f"Could not remove the Ollama update archive: {cleanup_error}"})
        if backup_dir and os.path.isdir(backup_dir) and not os.listdir(backup_dir):
            try:
                os.rmdir(backup_dir)
                if os.path.isdir(OLLAMA_BACKUP_DIR) and not os.listdir(OLLAMA_BACKUP_DIR):
                    os.rmdir(OLLAMA_BACKUP_DIR)
            except OSError as cleanup_error:
                _emit("error", {"message": f"Could not remove the empty Ollama backup folder: {cleanup_error}"})
        state.end_ollama_update()


def _emit(event, data):
    from . import ws_handlers
    ws_handlers._emit(event, data)
