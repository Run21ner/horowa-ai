"""
skills_handler.py — Skill discovery, metadata, Gemini tool generation,
and skill execution for HOROWA AI.

Each skill is a standalone .py file (see skills_plugins/) that declares:
    SKILL_NAME              str
    SKILL_DESCRIPTION       str
    SKILL_KEYWORDS          list[str]           (optional, default [])
    SKILL_APPROVAL_REQUIRED bool                (optional, default False)
    SKILL_PARAMETERS        dict                (optional, default {})
    SKILL_REQUIRED_PARAMS   list[str]           (optional, default [])
    SKILL_TOOLS             dict                (optional multi-tool definitions)
    def execute(args, approval_callback=None, minimize_callback=None) -> dict

execute() must return {"success": bool, "message": str, "data": Any}.
Anything it raises is caught here and turned into an error message —
skills can never crash the app or take down the tool-calling loop.
"""

import os
import importlib.util

from manager import PLUGINS_DIR, load_config, save_config
from .permissions import needs_confirmation, is_web_enabled as _web_on
from . import projects as _projects


def _hidden(mod):
    if getattr(mod, "SKILL_REQUIRES_WEB", False) and not _web_on():
        return True
    if getattr(mod, "SKILL_REQUIRES_PROJECT", False) and not _projects.get_active():
        return True
    return False

REQUIRED_ATTRS = ("SKILL_NAME", "SKILL_DESCRIPTION", "execute")


# ═══════════════════════════════════════════════════════════════
#  SKILL STATE
# ═══════════════════════════════════════════════════════════════

_disabled_skills = set()
_discovered      = []   # list of (fname, module, error)


# ═══════════════════════════════════════════════════════════════
#  SKILL DISCOVERY
# ═══════════════════════════════════════════════════════════════

def discover_skills(skills_dir=None):
    """Discover and load skill plugins from the skills directory.
    A skill missing SKILL_NAME / SKILL_DESCRIPTION / execute() is
    recorded with an error instead of being silently skipped, so
    it shows up (broken) in the Skills UI rather than vanishing."""
    global _discovered, _disabled_skills
    _discovered = []

    if skills_dir is None:
        cfg = load_config()
        skills_dir = cfg.get("skills_dir", PLUGINS_DIR)

    _disabled_skills = set(load_config().get("disabled_skills", []))

    if not os.path.isdir(skills_dir):
        return _discovered

    for fname in sorted(os.listdir(skills_dir)):
        if not fname.endswith(".py"):
            continue
        path = os.path.join(skills_dir, fname)
        try:
            spec = importlib.util.spec_from_file_location(fname[:-3], path)
            mod  = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            missing = [a for a in REQUIRED_ATTRS if not hasattr(mod, a)]
            if missing:
                raise AttributeError(f"Missing required attribute(s): {', '.join(missing)}")
            _discovered.append((fname, mod, None))
        except Exception as e:
            _discovered.append((fname, None, str(e)))

    return _discovered


def set_skill_enabled(fname, enabled):
    """Enable or disable a skill by filename."""
    global _disabled_skills

    if enabled:
        _disabled_skills.discard(fname)
    else:
        _disabled_skills.add(fname)

    try:
        cfg = load_config()
        cfg["disabled_skills"] = list(_disabled_skills)
        save_config(cfg)
    except Exception as e:
        print(f"[SKILLS] Failed to save: {e}")


def get_skill_module(fname):
    """Get a loaded skill module by filename."""
    for name, mod, err in _discovered:
        if name == fname:
            return mod
    return None


def _tool_specs(mod):
    """Return callable tool definitions for a plugin, including multi-tool plugins."""
    definitions = getattr(mod, "SKILL_TOOLS", None)
    if definitions:
        return [
            (
                name,
                definition.get("description", ""),
                definition.get("parameters", {}) or {},
                definition.get("required", []) or [],
            )
            for name, definition in definitions.items()
        ]
    return [(
        getattr(mod, "SKILL_NAME", None),
        getattr(mod, "SKILL_DESCRIPTION", ""),
        getattr(mod, "SKILL_PARAMETERS", {}) or {},
        getattr(mod, "SKILL_REQUIRED_PARAMS", []) or [],
    )]


def import_skill_file(src_path, skills_dir=None):
    """Copy an external .py file into the skills directory (used by the
    'Import Skill' button in Settings). Returns the destination path."""
    import shutil
    if skills_dir is None:
        cfg = load_config()
        skills_dir = cfg.get("skills_dir", PLUGINS_DIR)
    os.makedirs(skills_dir, exist_ok=True)
    dest = os.path.join(skills_dir, os.path.basename(src_path))
    shutil.copy2(src_path, dest)
    return dest


# ═══════════════════════════════════════════════════════════════
#  SKILL METADATA / LOOKUP (used by tools.py + the Skills UI)
# ═══════════════════════════════════════════════════════════════

def get_all_skills(include_disabled=True):
    """Return a list of dicts describing every discovered skill, for
    display in the Skills settings panel:
    {fname, name, description, keywords, approval_required, enabled, error}"""
    results = []
    for fname, mod, err in _discovered:
        enabled = fname not in _disabled_skills
        if mod is None:
            if include_disabled or enabled:
                results.append({
                    "fname": fname, "name": fname, "description": "",
                    "keywords": [], "approval_required": False,
                    "enabled": False, "error": err,
                })
            continue
        if not include_disabled and not enabled:
            continue
        results.append({
            "fname": fname,
            "name": getattr(mod, "SKILL_NAME", fname[:-3]),
            "description": getattr(mod, "SKILL_DESCRIPTION", ""),
            "keywords": getattr(mod, "SKILL_KEYWORDS", []) or [],
            "approval_required": bool(getattr(mod, "SKILL_APPROVAL_REQUIRED", False)),
            "enabled": enabled,
            "error": None,
        })
    return results


def find_skill_by_name(skill_name):
    """Locate the (fname, module) for a skill or named plugin tool.
    Skips disabled and broken (failed-to-load) skills."""
    for fname, mod, err in _discovered:
        if mod is None or fname in _disabled_skills or _hidden(mod):
            continue
        tool_names = getattr(mod, "SKILL_TOOLS", None)
        is_match = (
            skill_name in tool_names
            if tool_names
            else getattr(mod, "SKILL_NAME", None) == skill_name
        )
        if is_match:
            return fname, mod
    return None, None


def find_skills_by_keyword(text):
    """Return SKILL_NAMEs of enabled skills whose SKILL_KEYWORDS appear
    in `text` (lowercased). Used for fast-path keyword routing."""
    text = (text or "").lower()
    matches = []
    for fname, mod, err in _discovered:
        if mod is None or fname in _disabled_skills or _hidden(mod):
            continue
        keywords = getattr(mod, "SKILL_KEYWORDS", []) or []
        if any(kw.lower() in text for kw in keywords):
            matches.extend(
                getattr(mod, "SKILL_TOOLS", {}).keys()
                or [getattr(mod, "SKILL_NAME", fname[:-3])]
            )
    return matches


# ═══════════════════════════════════════════════════════════════
#  GEMINI TOOL GENERATION
# ═══════════════════════════════════════════════════════════════

_TYPE_MAP = {
    "string":  "STRING",
    "integer": "INTEGER",
    "number":  "NUMBER",
    "boolean": "BOOLEAN",
    "array":   "ARRAY",
}


def generate_gemini_tools(allowed_names=None):
    """Build a google.genai TOOLS list from every enabled, valid skill's
    metadata. Skills with no SKILL_PARAMETERS get an empty-object schema
    (Gemini requires an OBJECT schema even for zero-arg tools)."""
    from google.genai import types

    allowed = None if allowed_names is None else set(allowed_names)
    declarations = []
    for fname, mod, err in _discovered:
        if mod is None or fname in _disabled_skills or _hidden(mod):
            continue
        for name, description, params, required in _tool_specs(mod):
            if not name or (allowed is not None and name not in allowed):
                continue
            properties = {}
            for pname, pinfo in params.items():
                pinfo = pinfo or {}
                ptype = _TYPE_MAP.get(pinfo.get("type", "string"), "STRING")
                if ptype == "ARRAY":
                    item_info = pinfo.get("items") or {}
                    item_type = _TYPE_MAP.get(item_info.get("type", "string"), "STRING")
                    properties[pname] = types.Schema(
                        type=types.Type.ARRAY,
                        description=pinfo.get("description", ""),
                        items=types.Schema(
                            type=getattr(types.Type, item_type),
                            description=item_info.get("description", ""),
                        ),
                    )
                else:
                    properties[pname] = types.Schema(
                        type=getattr(types.Type, ptype),
                        description=pinfo.get("description", ""),
                    )

            declarations.append(types.FunctionDeclaration(
                name=name,
                description=description,
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties=properties,
                    required=required
                )
            ))

    if not declarations:
        return []
    return [types.Tool(function_declarations=declarations)]


def generate_json_schema_tools(allowed_names=None):
    """Build a plain JSON-schema tool list (name/description/parameters
    as a standard object schema) from every enabled, valid skill.
    Used by OpenAIProvider and AnthropicProvider, whose tool-calling
    APIs both accept this shape (OpenAI wraps it under "function",
    Anthropic uses it directly as "input_schema")."""
    allowed = None if allowed_names is None else set(allowed_names)
    tools = []
    for fname, mod, err in _discovered:
        if mod is None or fname in _disabled_skills or _hidden(mod):
            continue
        for name, description, params, required in _tool_specs(mod):
            if not name or (allowed is not None and name not in allowed):
                continue
            properties = {}
            for pname, pinfo in params.items():
                pinfo = pinfo or {}
                prop = {
                    "type": pinfo.get("type", "string"),
                    "description": pinfo.get("description", ""),
                }
                if prop["type"] == "array":
                    item_info = pinfo.get("items") or {}
                    prop["items"] = {
                        "type": item_info.get("type", "string"),
                        "description": item_info.get("description", ""),
                    }
                properties[pname] = prop

            tools.append({
                "name": name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            })
    return tools


def get_needs_approval():
    """Set of SKILL_NAMEs (not filenames) that require user confirmation."""
    names = set()
    for fname, mod, err in _discovered:
        if mod and fname not in _disabled_skills and getattr(mod, "SKILL_APPROVAL_REQUIRED", False):
            names.add(getattr(mod, "SKILL_NAME", fname[:-3]))
    return names


# ═══════════════════════════════════════════════════════════════
#  SKILL EXECUTION
# ═══════════════════════════════════════════════════════════════

def execute_skill(skill_name, args, confirm_callback=None, minimize_callback=None):
    """Find and run a skill by SKILL_NAME. ALWAYS returns a plain string
    — on failure (not found, disabled, denied, or an exception inside
    the skill), the string is an error message meant to be shown/spoken
    back to the AI, never a raised exception."""
    fname, mod = find_skill_by_name(skill_name)
    if mod is None:
        return f"Skill error: '{skill_name}' not found, disabled, or failed to load."

    try:
        if needs_confirmation(mod, args):
            if not confirm_callback:
                return "Action blocked: approval required but no approval channel available."
            desc = (args or {}).get("path") or (args or {}).get("command") \
                   or getattr(mod, "SKILL_DESCRIPTION", skill_name)
            reason = (args or {}).get("reason", "HOROWA wants to perform this action")
            if not confirm_callback(desc, reason):
                return "Action cancelled by user."

        if skill_name in (getattr(mod, "SKILL_TOOLS", {}) or {}):
            result = mod.execute_tool(
                skill_name,
                args or {},
                approval_callback=confirm_callback,
                minimize_callback=minimize_callback,
            )
        else:
            result = mod.execute(
                args or {},
                approval_callback=confirm_callback,
                minimize_callback=minimize_callback
            )
    except Exception as e:
        return f"Skill error ({skill_name}): {str(e)}"

    if isinstance(result, dict):
        if result.get("success", True):
            return str(result.get("message", "Done."))
        return f"Skill error ({skill_name}): {result.get('message', 'Unknown error')}"
    # Skills that return a plain string (not following the dict contract)
    # still work — treated as a successful result.
    return str(result)