import os
import subprocess

from core import projects

SKILL_NAME = "powershell"
SKILL_DESCRIPTION = "Run a PowerShell command on Windows."
SKILL_KEYWORDS = ["powershell", "windows command", "windows terminal"]
SKILL_APPROVAL_REQUIRED = True
SKILL_PARAMETERS = {
    "command": {"type": "string", "description": "PowerShell command to run"},
    "timeout": {"type": "integer", "description": "Timeout in seconds (default 30, maximum 120)"},
    "working_dir": {"type": "string", "description": "Optional working directory"},
}
SKILL_REQUIRED_PARAMS = ["command"]


def _is_windows():
    return os.name == "nt"


def _working_directory(value):
    if not isinstance(value, str):
        return None, "Working directory must be a string."

    active_project = projects.get_active()
    if active_project:
        resolved = projects.resolve(value or "")
        if not resolved:
            return None, "Working directory must be inside the active project."
    elif value:
        resolved = os.path.abspath(os.path.expanduser(value))
    else:
        return None, None

    if not os.path.isdir(resolved):
        return None, "Working directory does not exist or is not a directory."
    return resolved, None


def _kill_process_tree(process):
    error = None
    try:
        result = subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0 and process.poll() is None:
            error = (result.stderr or result.stdout or b"").decode(
                "utf-8", errors="replace"
            ).strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        if process.poll() is None:
            error = str(exc)
    if process.poll() is None:
        try:
            process.kill()
        except OSError as exc:
            if process.poll() is None:
                error = error or str(exc)
    return error


def _decode_output(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, str):
        return value
    return ""


def _combined_output(stdout, stderr):
    parts = []
    if stdout:
        parts.append(stdout)
    if stderr:
        parts.append(f"[stderr]\n{stderr}")
    output = "\n".join(parts) or "(no output)"
    if len(output) > 8000:
        output = output[:7976] + "\n... output truncated."
    return output


def execute(args, approval_callback=None, minimize_callback=None) -> dict:
    if not _is_windows():
        return {"success": False, "message": "PowerShell tool is available only on Windows."}

    args = args or {}
    command = args.get("command")
    if not isinstance(command, str) or not command.strip():
        return {"success": False, "message": "Command must be a non-empty string."}

    timeout = args.get("timeout", 30)
    if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 120:
        return {"success": False, "message": "Timeout must be an integer from 1 to 120 seconds."}

    working_dir, error = _working_directory(args.get("working_dir", ""))
    if error:
        return {"success": False, "message": error}

    try:
        process = subprocess.Popen(
            [
                "powershell.exe", "-NoProfile", "-NonInteractive",
                "-ExecutionPolicy", "Bypass", "-Command", command,
            ],
            cwd=working_dir,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as exc:
        return {"success": False, "message": f"Could not start PowerShell: {exc}"}

    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_error = _kill_process_tree(process)
        try:
            process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
                process.wait(timeout=5)
            except OSError as exc:
                kill_error = kill_error or str(exc)
            except subprocess.TimeoutExpired:
                kill_error = kill_error or "PowerShell did not exit after termination."
        message = f"PowerShell timed out after {timeout} seconds."
        if kill_error:
            message += f" Process-tree termination reported: {kill_error}"
        return {
            "success": False,
            "message": message,
            "data": {"returncode": process.returncode},
        }

    stdout = _decode_output(stdout).strip()
    stderr = _decode_output(stderr).strip()
    returncode = process.returncode
    return {
        "success": returncode == 0,
        "message": _combined_output(stdout, stderr),
        "data": {"returncode": returncode},
    }
