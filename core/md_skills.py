"""
skills/md_skills.py — SKILL.md discovery, parsing, and lookup.
Separate from agent_tools.py: these are prompt-injected instructions,
not callable tools.
"""
import os
import re
import yaml  # add to requirements.txt

from manager import SKILLS_MD_DIR, load_config

MAX_SKILL_CHARS = 2000  # context budget guard

_cache = {}  # name -> {name, description, keywords, body, path}


def get_md_dir():
    return load_config().get("skills_md_dir") or SKILLS_MD_DIR


def _parse(path):
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    m = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)$', raw, re.DOTALL)
    if not m:
        return None
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except Exception:
        meta = {}
    body = m.group(2).strip()[:MAX_SKILL_CHARS]
    folder = os.path.basename(os.path.dirname(path))
    return {
        "name": meta.get("name", folder),
        "description": meta.get("description", ""),
        "keywords": [k.lower() for k in meta.get("keywords", [])],
        "body": body,
        "path": path,
    }


def discover_md_skills():
    _cache.clear()
    directory = get_md_dir()
    if not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)
        return _cache
    for folder in os.listdir(directory):
        skill_path = os.path.join(directory, folder, "SKILL.md")
        if os.path.isfile(skill_path):
            parsed = _parse(skill_path)
            if parsed:
                _cache[parsed["name"].lower()] = parsed
    return _cache


def get_all_md_skills():
    return list(_cache.values())


def get_skill_by_name(name):
    return _cache.get(name.lower())


def find_skill_by_slash(query):
    """'/summarizing-emails do X' -> (skill, rest_of_query) or (None, query)"""
    m = re.match(r'^/([\w-]+)\s*(.*)$', query.strip())
    if not m:
        return None, query
    skill = get_skill_by_name(m.group(1))
    return skill, (m.group(2) or query)


def find_skill_by_keyword(query):
    """Cheap substring match, no second LLM call. First match wins."""
    lower = query.lower()
    for skill in _cache.values():
        if any(kw in lower for kw in skill["keywords"]):
            return skill
    return None