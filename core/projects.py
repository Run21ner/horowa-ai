import json
import os
import uuid
from threading import local

from manager import CONFIG_DIR

FILE = os.path.join(CONFIG_DIR, "projects.json")
_active = local()


def _load():
    try:
        with open(FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return []


def _save(items):
    with open(FILE, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2)


def list_projects():
    return _load()


def get_project(pid):
    return next((p for p in _load() if p["id"] == pid), None)


def add_project(name, path):
    items = _load()
    p = {
        "id": uuid.uuid4().hex[:8],
        "name": name.strip()[:60] or os.path.basename(path),
        "path": path,
    }
    items.append(p)
    _save(items)
    return p


def delete_project(pid):
    _save([p for p in _load() if p["id"] != pid])


def set_active(path):
    _active.path = path


def get_active():
    return getattr(_active, "path", None)


def resolve(rel):
    """Absolute path inside the active project, or None if it escapes it."""
    active = get_active()
    if not active:
        return None
    root = os.path.realpath(active)
    target = os.path.realpath(os.path.join(root, rel or ""))
    try:
        if os.path.commonpath([root, target]) != root:
            return None
    except ValueError:
        return None
    return target