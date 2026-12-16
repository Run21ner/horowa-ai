"""
open_url.py — HOROWA AI skill: open a URL in the default browser
"""
import webbrowser
import time

SKILL_NAME = "open_url"
SKILL_DESCRIPTION = "Open a URL or website in the default browser"
SKILL_KEYWORDS = ["open", "visit", "go to", "website", "url"]
SKILL_APPROVAL_REQUIRED = False
SKILL_REQUIRES_WEB = True

SKILL_PARAMETERS = {
    "url": {"type": "string", "description": "Full URL to open"}
}
SKILL_REQUIRED_PARAMS = ["url"]


def execute(args, approval_callback=None, minimize_callback=None):
    url = (args.get("url") or "").strip()
    if not url:
        return {"success": False, "message": "URL cannot be empty."}

    try:
        if not url.startswith("http"):
            url = "https://" + url
        webbrowser.open(url)
        time.sleep(1.0)
        if minimize_callback:
            minimize_callback()
        return {"success": True, "message": f"Opened {url}."}
    except Exception as e:
        return {"success": False, "message": f"Could not open {url}: {e}"}