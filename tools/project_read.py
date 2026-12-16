import os
from core import projects

SKILL_NAME = "project_read"
SKILL_DESCRIPTION = "Read a text file inside the linked project. Path is relative to the project root."
SKILL_REQUIRES_PROJECT = True
SKILL_READ_ONLY = True
SKILL_PARAMETERS = {"path": {"type": "string", "description": "Relative file path"}}
SKILL_REQUIRED_PARAMS = ["path"]


def execute(args, approval_callback=None, minimize_callback=None):
    p = projects.resolve(args.get("path", ""))
    if not p or not os.path.isfile(p):
        return {"success": False, "message": "Path is outside the project or not a file."}
    with open(p, encoding="utf-8", errors="replace") as f:
        return {"success": True, "message": f.read(30000)}
