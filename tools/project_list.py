import os
from core import projects

SKILL_NAME = "project_list"
SKILL_DESCRIPTION = "List files and folders inside the linked project. Path is relative to the project root ('' for root)."
SKILL_REQUIRES_PROJECT = True
SKILL_READ_ONLY = True
SKILL_PARAMETERS = {"path": {"type": "string", "description": "Relative folder path"}}


def execute(args, approval_callback=None, minimize_callback=None):
    p = projects.resolve(args.get("path", ""))
    if not p or not os.path.isdir(p):
        return {"success": False, "message": "Path is outside the project or not a folder."}
    out = [e + ("/" if os.path.isdir(os.path.join(p, e)) else "") for e in sorted(os.listdir(p))[:200]]
    return {"success": True, "message": "\n".join(out) or "(empty)"}
