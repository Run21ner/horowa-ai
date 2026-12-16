import requests

from manager import load_config

SKILL_NAME = "web_search"
SKILL_DESCRIPTION = "Search the web. Returns titles, URLs and snippets. Use read_webpage to open a result."
SKILL_REQUIRES_WEB = True
SKILL_READ_ONLY = True
SKILL_PARAMETERS = {"query": {"type": "string", "description": "Search query"}}
SKILL_REQUIRED_PARAMS = ["query"]


def execute(args, approval_callback=None, minimize_callback=None):
    key = load_config().get("api_keys", {}).get("brave_search")
    if not key:
        return {"success": False, "message": "No Brave API key set in Settings."}
    try:
        response = requests.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": str(args.get("query", ""))[:200], "count": 5},
            headers={"X-Subscription-Token": key, "Accept": "application/json"},
            timeout=10,
        )
        response.raise_for_status()
        results = response.json().get("web", {}).get("results", [])
    except Exception as error:
        return {"success": False, "message": f"Search failed: {error}"}
    if not results:
        return {"success": True, "message": "No results."}
    lines = [
        f"{result.get('title', '')}\n{result.get('url', '')}\n{result.get('description', '')}"
        for result in results[:5]
    ]
    return {"success": True, "message": "\n\n".join(lines)}