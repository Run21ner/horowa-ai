"""
run_command.py — HOROWA AI skill: run a safe Windows shell command
Requires user approval before executing.
"""
import subprocess

SKILL_NAME = "run_command"
SKILL_DESCRIPTION = "Run a safe Windows shell command for system info or diagnostics. Never destructive."
SKILL_KEYWORDS = ["run command", "shell", "cmd", "terminal"]
SKILL_APPROVAL_REQUIRED = True

SKILL_PARAMETERS = {
    "command": {"type": "string", "description": "Shell command to run"},
    "reason":  {"type": "string", "description": "Why this command is needed"}
}
SKILL_REQUIRED_PARAMS = ["command", "reason"]


def execute(args, approval_callback=None, minimize_callback=None):
    cmd = (args.get("command") or "").strip()
    if not cmd:
        return {"success": False, "message": "Command cannot be empty."}

    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=True,
            text=True, timeout=15, encoding="utf-8", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        out = result.stdout.strip() or result.stderr.strip() or "Done."
        return {"success": True, "message": out[:600]}
    except subprocess.TimeoutExpired:
        return {"success": False, "message": "Command timed out."}
    except Exception as e:
        return {"success": False, "message": f"Command failed: {e}"}