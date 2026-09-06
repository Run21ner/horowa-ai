"""
agent_tools.py — Dynamic tool registry + AI agent for HOROWA AI

Merged from tools.py and agent.py: both were the tool-calling plumbing
for skills (registry/execution + the Gemini tool-calling loop), so
they now live together in one module.

Tool logic itself lives in skills_plugins/ (discovered by
skills_handler.py). This module:
  1. Asks skills_handler to build the Gemini TOOLS list from whatever
     skills are currently discovered + enabled.
  2. Routes execute_tool(name, args) calls to the matching skill.
  3. Holds shared runtime refs (speech callback, Gemini client/model)
     that skills need but shouldn't be handed explicitly on every call.
  4. Provides HorowaAgent, which runs the Gemini tool-calling loop.

TOOLS and NEEDS_APPROVAL are mutated IN PLACE (never reassigned), so
code elsewhere that did `from .tools import TOOLS` continues to see
live data after refresh_tools() runs — no re-import needed.
"""

from google import genai
from google.genai import types

from . import skills_handler


# ═══════════════════════════════════════════════════════════════
#  SHARED RUNTIME REFS (available to skill files via get_* below)
# ═══════════════════════════════════════════════════════════════

_speech_callback = None
_gemini_client    = None
_gemini_model     = None


def set_speech_callback(fn):
    global _speech_callback
    _speech_callback = fn


def set_gemini_refs(client, model):
    global _gemini_client, _gemini_model
    _gemini_client = client
    _gemini_model  = model


def get_speech_callback():
    return _speech_callback


def get_gemini_refs():
    return _gemini_client, _gemini_model


# ═══════════════════════════════════════════════════════════════
#  LIVE TOOL REGISTRY
# ═══════════════════════════════════════════════════════════════

TOOLS = []               # list — mutated in place, see module docstring
NEEDS_APPROVAL = set()   # set of SKILL_NAMEs requiring confirmation


def refresh_tools(skills_dir=None):
    """Re-discover skill files and rebuild TOOLS / NEEDS_APPROVAL.
    Call this on startup and whenever skills are added, removed,
    imported, or enabled/disabled (Settings → Skills already does)."""
    skills_handler.discover_skills(skills_dir)

    TOOLS.clear()
    TOOLS.extend(skills_handler.generate_gemini_tools())

    NEEDS_APPROVAL.clear()
    NEEDS_APPROVAL.update(skills_handler.get_needs_approval())

    return TOOLS


# Populate the registry as soon as this module loads. If skills_plugins/
# is empty or missing this just yields an empty TOOLS list — not an error.
refresh_tools()


# ═══════════════════════════════════════════════════════════════
#  TOOL EXECUTION
# ═══════════════════════════════════════════════════════════════

def execute_tool(name, args, confirm_callback=None, minimize_callback=None):
    """Execute a tool (skill) by name. Errors are always returned as a
    string, never raised, so a broken skill can't crash the
    tool-calling loop."""
    try:
        return skills_handler.execute_skill(
            name, args,
            confirm_callback=confirm_callback,
            minimize_callback=minimize_callback
        )
    except Exception as e:
        return f"Tool error ({name}): {str(e)}"


# ═══════════════════════════════════════════════════════════════
#  HOROWA AGENT
# ═══════════════════════════════════════════════════════════════

class HorowaAgent:
    """AI agent that can call tools to interact with the system."""

    def __init__(self, api_key, model_name, system_prompt,
                 confirm_callback=None, minimize_callback=None,
                 speech_callback=None, gemini_client=None):
        self.client            = gemini_client or genai.Client(api_key=api_key)
        self.model_name        = model_name
        self.system_prompt     = system_prompt
        self.confirm_callback  = confirm_callback
        self.minimize_callback = minimize_callback
        self.speech_callback   = speech_callback
        self.history           = []

    def run(self, query):
        """Process a query with tool-calling loop."""
        self.history.append(types.Content(
            role="user", parts=[types.Part(text=query)]
        ))

        messages = list(self.history)

        # Tool-calling loop (max 6 iterations)
        for _ in range(6):
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=messages,
                config=types.GenerateContentConfig(
                    tools=TOOLS,
                    system_instruction=self.system_prompt
                )
            )

            candidate = response.candidates[0]
            parts     = candidate.content.parts
            has_tool_call = any(
                hasattr(p, 'function_call') and p.function_call for p in parts
            )

            # If no tool call, return the text response
            if not has_tool_call:
                text = "".join(
                    p.text for p in parts if hasattr(p, 'text') and p.text
                ).strip()
                self.history.append(types.Content(
                    role="model", parts=[types.Part(text=text)]
                ))
                if len(self.history) > 40:
                    self.history = self.history[-40:]
                return text

            # Process tool calls
            messages.append(candidate.content)

            tool_results = []
            for part in parts:
                if hasattr(part, 'function_call') and part.function_call:
                    fc     = part.function_call
                    result = execute_tool(
                        fc.name,
                        dict(fc.args),
                        confirm_callback=self.confirm_callback,
                        minimize_callback=self.minimize_callback
                    )
                    tool_results.append(types.Part(
                        function_response=types.FunctionResponse(
                            name=fc.name,
                            response={"result": result}
                        )
                    ))

            messages.append(types.Content(role="user", parts=tool_results))

        return "Agent loop limit reached."

    def clear_memory(self):
        """Clear conversation history."""
        self.history = []


# Backwards-compatibility alias
LeoAgent = HorowaAgent