import re
from threading import local

from manager import load_config, save_config

AUTO, ASK_ALL, ALLOW_ALL = "auto", "ask_all", "allow_all"
MODES = (AUTO, ASK_ALL, ALLOW_ALL)

_web_enabled = local()

_DANGEROUS = re.compile(
    r"\b(?:rm|rmdir|del|erase|format|shutdown|reboot|taskkill|reg|powershell|"
    r"cmd|curl|wget|chmod|chown|mkfs|dd|sudo|pip|npm)\b|\.\.[\\/]",
    re.I,
)
_SHELL_META = re.compile(r"[>|;&]")
_RISKY_NAME = re.compile(
    r"write|delete|remove|shell|command|exec|run|file|kill|install|move|rename", re.I
)


def get_mode():
    mode = load_config().get("permission_mode", AUTO)
    return mode if mode in MODES else AUTO


def set_mode(mode):
    if mode not in MODES:
        return False
    cfg = load_config()
    cfg["permission_mode"] = mode
    save_config(cfg)
    return True


def confirm_builtin():
    """Built-in tools (save_memory) skip the prompt only in Allow all."""
    return get_mode() != ALLOW_ALL


def needs_confirmation(mod, args):
    mode = get_mode()
    if mode == ALLOW_ALL:
        return False
    if mode == ASK_ALL:
        return True
    if getattr(mod, "SKILL_APPROVAL_REQUIRED", False):
        return True
    if _RISKY_NAME.search(str(getattr(mod, "SKILL_NAME", "") or "")):
        return True
    if getattr(mod, "SKILL_READ_ONLY", False):
        return False
    for name, value in (args or {}).items():
        if not isinstance(value, str):
            continue
        if _DANGEROUS.search(value):
            return True
        if str(name).lower() in {"command", "cmd", "shell"} and _SHELL_META.search(value):
            return True
    return False


def set_web_enabled(value):
    _web_enabled.enabled = bool(value)


def is_web_enabled():
    return getattr(_web_enabled, "enabled", False)