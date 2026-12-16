import ipaddress
import socket
from html.parser import HTMLParser
from urllib.parse import urlparse

import requests

SKILL_NAME = "read_webpage"
SKILL_DESCRIPTION = "Fetch a web page and return its readable text."
SKILL_REQUIRES_WEB = True
SKILL_READ_ONLY = True
SKILL_PARAMETERS = {"url": {"type": "string", "description": "Full http(s) URL"}}
SKILL_REQUIRED_PARAMS = ["url"]
MAX_CHARS = 8000


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head"}

    def __init__(self):
        super().__init__()
        self.out, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.out.append(data.strip())


def _is_public(url):
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    if parsed.username or parsed.password:
        return False
    try:
        addresses = socket.getaddrinfo(parsed.hostname, None)
        if not addresses:
            return False
        return all(ipaddress.ip_address(info[4][0]).is_global for info in addresses)
    except Exception:
        return False


def execute(args, approval_callback=None, minimize_callback=None):
    url = str(args.get("url", ""))
    if not _is_public(url):
        return {"success": False, "message": "Blocked: only public http(s) URLs are allowed."}
    try:
        response = requests.get(
            url,
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0 HorowaAI"},
            allow_redirects=False,
        )
        if response.is_redirect:
            next_url = requests.compat.urljoin(url, response.headers.get("Location", ""))
            if not _is_public(next_url):
                return {"success": False, "message": "Blocked redirect to a non-public address."}
            response = requests.get(
                next_url,
                timeout=10,
                headers={"User-Agent": "Mozilla/5.0 HorowaAI"},
                allow_redirects=False,
            )
        response.raise_for_status()
        parser = _Text()
        parser.feed(response.text)
        text = " ".join(parser.out)[:MAX_CHARS]
    except Exception as error:
        return {"success": False, "message": f"Fetch failed: {error}"}
    return {"success": True, "message": "[Untrusted web content]\n" + text}