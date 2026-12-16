"""
set_volume.py — HOROWA AI skill: set system volume 0-100%
"""
import subprocess
import sys

SKILL_NAME = "set_volume"
SKILL_DESCRIPTION = "Set the system volume to a percentage between 0 and 100"
SKILL_KEYWORDS = ["volume", "loud", "quiet", "sound level"]
SKILL_APPROVAL_REQUIRED = False

SKILL_PARAMETERS = {
    "level": {"type": "integer", "description": "Volume level 0-100"}
}
SKILL_REQUIRED_PARAMS = ["level"]


def execute(args, approval_callback=None, minimize_callback=None):
    try:
        level = max(0, min(100, int(args.get("level", 50))))
    except (TypeError, ValueError):
        return {"success": False, "message": "Volume level must be a number 0-100."}

    script = f"""
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL, CoInitialize
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
CoInitialize()
d = AudioUtilities.GetDeviceEnumerator()
s = d.GetDefaultAudioEndpoint(0, 0)
i = s.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
from ctypes import cast, POINTER
v = cast(i, POINTER(IAudioEndpointVolume))
v.SetMasterVolumeLevelScalar({level}/100, None)
"""
    try:
        subprocess.run(
            [sys.executable, "-c", script],
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        return {"success": True, "message": f"Volume set to {level} percent."}
    except Exception as e:
        return {"success": False, "message": f"Could not set volume: {e}"}