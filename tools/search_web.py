"""
search_web.py — HOROWA AI skill: Google search in the browser
"""
import webbrowser
import time

SKILL_NAME = "search_web"
SKILL_DESCRIPTION = "Search Google for something and open results in browser"
SKILL_KEYWORDS = ["search", "google", "look up", "find"]
SKILL_APPROVAL_REQUIRED = False
SKILL_REQUIRES_WEB = True
SKILL_READ_ONLY = True

SKILL_PARAMETERS = {
    "query": {"type": "string", "description": "Search query"}
}
SKILL_REQUIRED_PARAMS = ["query"]


def execute(args, approval_callback=None, minimize_callback=None):
    query = (args.get("query") or "").strip()
    if not query:
        return {"success": False, "message": "Search query cannot be empty."}

    try:
        webbrowser.open(f"https://www.google.com/search?q={query.replace(' ', '+')}")
        time.sleep(1.0)
        if minimize_callback:
            minimize_callback()
        return {"success": True, "message": f"Searched for: {query}"}
    except Exception as e:
        return {"success": False, "message": f"Search failed: {e}"}