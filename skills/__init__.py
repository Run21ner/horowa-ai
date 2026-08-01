"""
skills package — Tool execution, skill discovery, and AI agent
"""

from .tools import TOOLS, execute_tool, NEEDS_APPROVAL
from .skills_handler import discover_skills, set_skill_enabled, _disabled_skills
from .agent import HorowaAgent, LeoAgent

__all__ = [
    'TOOLS',
    'execute_tool', 
    'NEEDS_APPROVAL',
    'discover_skills',
    'set_skill_enabled',
    '_disabled_skills',
    'HorowaAgent',
    'LeoAgent',
]