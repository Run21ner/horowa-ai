"""
write_file.py — HOROWA AI skill: write/create a file with given content
Requires user approval before executing.
"""
import os

SKILL_NAME = "write_file"
SKILL_DESCRIPTION = "Write or create a file with given content, at a full path or a common folder (desktop, downloads, documents) plus filename. Requires user approval."
SKILL_KEYWORDS = ["write file", "create file", "save file"]
SKILL_APPROVAL_REQUIRED = True

SKILL_PARAMETERS = {
    "path":     {"type": "string", "description": "Filename, or full path. If just a filename, use the 'location' param for where to put it."},
    "content":  {"type": "string", "description": "Content to write"},
    "location": {"type": "string", "description": "Optional: 'desktop', 'downloads', 'documents', or a full folder path. Defaults to desktop if path has no folder."},
}
SKILL_REQUIRED_PARAMS = ["path", "content"]

_COMMON_FOLDERS = {
    "desktop":   lambda: os.path.join(os.path.expanduser("~"), "Desktop"),
    "downloads": lambda: os.path.join(os.path.expanduser("~"), "Downloads"),
    "documents": lambda: os.path.join(os.path.expanduser("~"), "Documents"),
}


def _resolve_path(path, location):
    path = path.strip().strip('"')
    if os.path.isabs(path):
        return path

    parts = path.replace("\\", "/").split("/")
    if len(parts) > 1 and parts[0].lower() in _COMMON_FOLDERS:
        folder = _COMMON_FOLDERS[parts[0].lower()]()
        return os.path.join(folder, *parts[1:])

    location = (location or "").strip().strip('"')
    if location:
        loc = location.lower()
        if loc in _COMMON_FOLDERS:
            return os.path.join(_COMMON_FOLDERS[loc](), path)
        if os.path.isabs(location):
            return os.path.join(location, path)

    return os.path.join(_COMMON_FOLDERS["desktop"](), path)


def execute(args, approval_callback=None, minimize_callback=None):
    raw_path = (args.get("path") or "").strip()
    content = args.get("content", "")
    location = args.get("location", "")
    if not raw_path:
        return {"success": False, "message": "File path cannot be empty."}

    try:
        path = _resolve_path(raw_path, location)
        parent = os.path.dirname(path)
        os.makedirs(parent if parent else ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return {"success": True, "message": f"Written to {path}."}
    except Exception as e:
        return {"success": False, "message": f"Could not write file: {e}"}