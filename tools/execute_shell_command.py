"""
execute_shell_command.py — run a Windows shell command, gated by approval.
"""
import subprocess

SKILL_NAME              = "execute_shell_command"
SKILL_DESCRIPTION       = "Execute a shell command on the user's Windows machine and return its output."
SKILL_KEYWORDS          = ["run command", "shell", "cmd", "execute", "terminal"]
SKILL_APPROVAL_REQUIRED = True
SKILL_PARAMETERS        = {
    "command": {"type": "string", "description": "The shell command to execute."}
}
SKILL_REQUIRED_PARAMS   = ["command"]

TIMEOUT_SECONDS = 30


def execute(args, approval_callback=None, minimize_callback=None):
    command = (args or {}).get("command", "").strip()
    if not command:
        return {"success": False, "message": "No command provided."}

    try:
        result = subprocess.run(
            command, shell=True, capture_output=True, text=True,
            timeout=TIMEOUT_SECONDS, encoding="utf-8", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        out = (result.stdout or "").strip()
        err = (result.stderr or "").strip()
        output = out if result.returncode == 0 else (err or out or f"Exit code {result.returncode}")
        return {
            "success": result.returncode == 0,
            "message": output[:2000] or "(no output)",
            "data": {"returncode": result.returncode},
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "message": f"Command timed out after {TIMEOUT_SECONDS}s."}
    except Exception as e:
        return {"success": False, "message": f"Execution failed: {e}"}