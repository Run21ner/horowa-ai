import os
from core import projects

SKILL_NAME = "project_write"
SKILL_DESCRIPTION = "Create or overwrite a file inside the linked project with the given full content."
SKILL_REQUIRES_PROJECT = True
SKILL_APPROVAL_REQUIRED = True
SKILL_PARAMETERS = {
    "path": {"type": "string", "description": "Relative file path"},
    "content": {"type": "string", "description": "Full new file content"},
}
SKILL_REQUIRED_PARAMS = ["path", "content"]


def execute(args, approval_callback=None, minimize_callback=None):
    p = projects.resolve(args.get("path", ""))
    if not p or os.path.isdir(p):
        return {"success": False, "message": "Path is outside the project or is a folder."}
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(str(args.get("content", "")))
    return {"success": True, "message": f"Wrote {args.get('path')}"}
