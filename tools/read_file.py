"""
read_file.py — HOROWA AI skill: read contents of a file (1500-char preview)
"""
import os

SKILL_NAME = "read_file"
SKILL_DESCRIPTION = "Read contents of a file"
SKILL_KEYWORDS = ["read file", "open file", "show file"]
SKILL_APPROVAL_REQUIRED = False

SKILL_PARAMETERS = {
    "path": {"type": "string", "description": "Full file path to read"}
}
SKILL_REQUIRED_PARAMS = ["path"]


def execute(args, approval_callback=None, minimize_callback=None):
    path = (args.get("path") or "").strip()
    if not path:
        return {"success": False, "message": "File path cannot be empty."}
    if not os.path.exists(path):
        return {"success": False, "message": f"File not found: {path}"}

    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()[:1500]
        return {"success": True, "message": content}
    except Exception as e:
        return {"success": False, "message": f"Could not read file: {e}"}