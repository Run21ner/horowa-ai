"""
web_search_retrieve.py — returns real search results (text) to the AI.
Default: Exa hosted MCP, keyless (rate-limited). Optional keys in Settings:
  api_keys.exa          -> lifts Exa rate limits
  api_keys.brave_search -> used as fallback if Exa fails/rate-limits
"""
import json
import requests

SKILL_NAME = "web_search_retrieve"
SKILL_DESCRIPTION = ("Search the web and return text results with source URLs for "
                     "current information. Does NOT open a browser.")
SKILL_KEYWORDS = ["latest", "current", "news", "recent", "look up", "search the web"]
SKILL_APPROVAL_REQUIRED = False
SKILL_REQUIRES_WEB = True
SKILL_READ_ONLY = True

SKILL_PARAMETERS = {"query": {"type": "string", "description": "Search query"}}
SKILL_REQUIRED_PARAMS = ["query"]

EXA_URL = "https://mcp.exa.ai/mcp?tools=web_search_exa"
MAX_CHARS = 3000   # keep tool output small for local-model context windows


def _exa(query, api_key):
    headers = {"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream"}
    if api_key:
        headers["x-api-key"] = api_key
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "web_search_exa", "arguments": {"query": query}}}
    r = requests.post(EXA_URL, headers=headers, json=body, timeout=20)
    r.raise_for_status()

    # Response may be plain JSON or SSE ("data: {...}")
    payload = None
    if "text/event-stream" in r.headers.get("content-type", ""):
        for line in r.text.splitlines():
            if line.startswith("data:"):
                payload = json.loads(line[5:].strip())
    else:
        payload = r.json()
    if not payload or "error" in payload:
        raise RuntimeError(str((payload or {}).get("error", "empty response")))
    parts = payload.get("result", {}).get("content", [])
    return "\n".join(p.get("text", "") for p in parts if p.get("type") == "text")


def _brave(query, api_key):
    r = requests.get("https://api.search.brave.com/res/v1/web/search",
                     headers={"Accept": "application/json", "X-Subscription-Token": api_key},
                     params={"q": query, "count": 5}, timeout=10)
    r.raise_for_status()
    res = r.json().get("web", {}).get("results", [])[:5]
    return "\n".join(f"- {x.get('title','')}: {x.get('description','')} ({x.get('url','')})" for x in res)


def execute(args, approval_callback=None, minimize_callback=None):
    from manager import load_config
    query = (args.get("query") or "").strip()
    if not query:
        return {"success": False, "message": "Search query cannot be empty."}

    keys = load_config().get("api_keys", {})
    try:
        text = _exa(query, keys.get("exa", ""))
        if text.strip():
            return {"success": True, "message": text[:MAX_CHARS]}
    except Exception as e:
        exa_err = str(e)
    else:
        exa_err = "no results"

    if keys.get("brave_search"):
        try:
            text = _brave(query, keys["brave_search"])
            return {"success": True, "message": text[:MAX_CHARS] or "No results found."}
        except Exception as e:
            return {"success": False, "message": f"Exa failed ({exa_err}); Brave failed ({e})."}
    return {"success": False, "message": f"Search failed ({exa_err}). Add an Exa or Brave key in Settings to raise limits."}