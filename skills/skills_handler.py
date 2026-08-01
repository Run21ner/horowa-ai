"""
skills_handler.py — Skill discovery and management
"""

import os
import importlib.util
import json

from manager import PLUGINS_DIR, load_config, save_config


# ═══════════════════════════════════════════════════════════════
#  SKILL STATE
# ═══════════════════════════════════════════════════════════════

_disabled_skills = set()
_discovered      = []   # list of (fname, module, error)


# ═══════════════════════════════════════════════════════════════
#  SKILL DISCOVERY
# ═══════════════════════════════════════════════════════════════

def discover_skills(skills_dir=None):
    """Discover and load skill plugins from the skills directory."""
    global _discovered
    _discovered = []
    
    if skills_dir is None:
        cfg = load_config()
        skills_dir = cfg.get("skills_dir", PLUGINS_DIR)
    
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

    # Persist to config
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