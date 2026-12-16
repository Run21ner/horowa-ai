"""
open_app.py — HOROWA AI skill: open any application by name
"""
import subprocess
import time

SKILL_NAME = "open_app"
SKILL_DESCRIPTION = "Open any application on the computer by name"
SKILL_KEYWORDS = ["open", "launch", "run", "start"]
SKILL_APPROVAL_REQUIRED = False

SKILL_PARAMETERS = {
    "app_name": {"type": "string", "description": "Name of the app to open"}
}
SKILL_REQUIRED_PARAMS = ["app_name"]


def execute(args, approval_callback=None, minimize_callback=None):
    app_name = (args.get("app_name") or "").strip()
    if not app_name:
        return {"success": False, "message": "App name cannot be empty."}

    try:
        try:
            import ctypes
            ret = ctypes.windll.shell32.ShellExecuteW(
                None, "open", app_name, None, None, 10
            )
            if ret <= 32:
                raise Exception(f"ShellExecute returned {ret}")
        except Exception:
            subprocess.Popen(
                f'start "" "{app_name}"',
                shell=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )

        time.sleep(1.5)
        if minimize_callback:
            minimize_callback()

        return {"success": True, "message": f"Opened {app_name}."}
    except Exception as e:
        return {"success": False, "message": f"Could not open {app_name}: {e}"}