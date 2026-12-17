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

import os

from google import genai
from google.genai import types

from . import skills_handler
from . import permissions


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


_MEMORY_TOOL = types.Tool(function_declarations=[
    types.FunctionDeclaration(
        name="save_memory",
        description="Save a useful fact or preference to persistent memory.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "text": types.Schema(
                    type=types.Type.STRING,
                    description="The fact or preference to remember.",
                )
            },
            required=["text"],
        ),
    )
])


def current_tools(allowed_names=None):
    allowed = None if allowed_names is None else set(allowed_names)
    tools = list(skills_handler.generate_gemini_tools(allowed))
    if allowed is None or "save_memory" in allowed:
        tools.append(_MEMORY_TOOL)
    return tools


def refresh_tools(skills_dir=None):
    """Re-discover skill files and rebuild TOOLS / NEEDS_APPROVAL.
    Call this on startup and whenever skills are added, removed,
    imported, or enabled/disabled (Settings → Skills already does)."""
    skills_handler.discover_skills(skills_dir)

    TOOLS.clear()
    TOOLS.extend(skills_handler.generate_gemini_tools())
    TOOLS.append(_MEMORY_TOOL)

    NEEDS_APPROVAL.clear()
    NEEDS_APPROVAL.update(skills_handler.get_needs_approval())

    return TOOLS


# Populate the registry as soon as this module loads. If skills_plugins/
# is empty or missing this just yields an empty TOOLS list — not an error.
refresh_tools()


# ═══════════════════════════════════════════════════════════════
#  TOOL EXECUTION
# ═══════════════════════════════════════════════════════════════

def save_memory(text, confirm_callback=None):
    from manager import MEMORY_FILE

    text = text.strip()
    if confirm_callback and permissions.confirm_builtin() \
            and not confirm_callback("save_memory", f"Remember: {text[:80]}…"):
        return "Memory save declined by user."
    os.makedirs(os.path.dirname(MEMORY_FILE), exist_ok=True)
    with open(MEMORY_FILE, "a", encoding="utf-8") as f:
        f.write(f"- {text}\n")
    return "Saved to memory."


def generate_json_schema_tools(allowed_names=None):
    """Include plugin tools and the built-in persistent-memory tool."""
    allowed = None if allowed_names is None else set(allowed_names)
    tools = skills_handler.generate_json_schema_tools(allowed)
    if allowed is None or "save_memory" in allowed:
        tools.append({
            "name": "save_memory",
            "description": "Save a useful fact or preference to persistent memory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {
                        "type": "string",
                        "description": "The fact or preference to remember.",
                    }
                },
                "required": ["text"],
            },
        })
    return tools


def execute_tool(name, args, confirm_callback=None, minimize_callback=None,
                 tool_callback=None):
    """Execute a tool (skill) by name. Errors are always returned as a
    string, never raised, so a broken skill can't crash the
    tool-calling loop."""
    if tool_callback:
        try:
            tool_callback({"phase": "start", "name": name, "args": args})
        except Exception:
            pass
    try:
        if name == "save_memory":
            result = save_memory((args or {}).get("text", ""), confirm_callback)
        else:
            result = skills_handler.execute_skill(
                name, args,
                confirm_callback=confirm_callback,
                minimize_callback=minimize_callback
            )
    except Exception as e:
        result = f"Tool error ({name}): {str(e)}"
    if tool_callback:
        try:
            tool_callback({"phase": "end", "name": name, "result": str(result)[:300]})
        except Exception:
            pass
    return result


# ═══════════════════════════════════════════════════════════════
#  HOROWA AGENT
# ═══════════════════════════════════════════════════════════════

class HorowaAgent:
    """AI agent that can call tools to interact with the system."""

    def __init__(self, api_key, model_name, system_prompt,
                 confirm_callback=None, minimize_callback=None,
                 speech_callback=None, gemini_client=None,
                 tool_callback=None, allowed_tools=None, max_iterations=6,
                 tool_executor=None):
        self.client            = gemini_client or genai.Client(api_key=api_key)
        self.model_name        = model_name
        self.system_prompt     = system_prompt
        self.confirm_callback  = confirm_callback
        self.minimize_callback = minimize_callback
        self.speech_callback   = speech_callback
        self.tool_callback     = tool_callback
        self.allowed_tools     = None if allowed_tools is None else set(allowed_tools)
        self.max_iterations    = max_iterations
        self.tool_executor     = tool_executor
        self.history           = []

    def run(self, query, extra_context="", temperature=0.7,
            stream_callback=None, tool_callback=None, cancel_check=None, sid=None):
        """Process a query with tool-calling loop."""
        self.history.append(types.Content(
            role="user", parts=[types.Part(text=query)]
        ))

        messages = list(self.history)
        system_instruction = "\n\n".join(
            part for part in (self.system_prompt, extra_context) if part
        )

        for _ in range(self.max_iterations):
            if sid is not None and cancel_check and cancel_check(sid):
                return "*(stopped)*"
            stream = self.client.models.generate_content_stream(
                model=self.model_name,
                contents=messages,
                config=types.GenerateContentConfig(
                    tools=current_tools(self.allowed_tools),
                    system_instruction=system_instruction,
                    temperature=temperature,
                )
            )

            text_buf = ""
            function_calls = []
            function_call_parts = []
            final_content = None
            for chunk in stream:
                if sid is not None and cancel_check and cancel_check(sid):
                    if text_buf:
                        self.history.append(types.Content(
                            role="model", parts=[types.Part(text=text_buf)]
                        ))
                        self.history = self.history[-40:]
                    return f"{text_buf}\n\n*(stopped)*" if text_buf else "*(stopped)*"

                candidates = getattr(chunk, "candidates", None) or []
                candidate = candidates[0] if candidates else None
                if not candidate or not candidate.content:
                    continue
                final_content = candidate.content
                for part in candidate.content.parts:
                    if hasattr(part, "function_call") and part.function_call:
                        function_calls.append(part.function_call)
                        function_call_parts.append(part)
                    elif hasattr(part, "text") and part.text:
                        text_buf += part.text
                        if stream_callback:
                            stream_callback(part.text)

            if sid is not None and cancel_check and cancel_check(sid):
                if text_buf:
                    self.history.append(types.Content(
                        role="model", parts=[types.Part(text=text_buf)]
                    ))
                    self.history = self.history[-40:]
                return f"{text_buf}\n\n*(stopped)*" if text_buf else "*(stopped)*"

            # If no tool call, return the text response
            if not function_calls:
                text = text_buf.strip()
                self.history.append(types.Content(
                    role="model", parts=[types.Part(text=text)]
                ))
                if len(self.history) > 40:
                    self.history = self.history[-40:]
                return text

            # Process tool calls
            model_parts = []
            if text_buf:
                model_parts.append(types.Part(text=text_buf))
            model_parts.extend(function_call_parts)
            model_role = getattr(final_content, "role", None) or "model"
            messages.append(types.Content(role=model_role, parts=model_parts))

            tool_results = []
            for function_call in function_calls:
                if sid is not None and cancel_check and cancel_check(sid):
                    if text_buf:
                        self.history.append(types.Content(
                            role="model", parts=[types.Part(text=text_buf)]
                        ))
                        self.history = self.history[-40:]
                    return f"{text_buf}\n\n*(stopped)*" if text_buf else "*(stopped)*"
                if (
                    self.allowed_tools is not None
                    and function_call.name not in self.allowed_tools
                ):
                    result = f"Tool not allowed for this subagent: {function_call.name}"
                else:
                    executor = self.tool_executor or execute_tool
                    result = executor(
                        function_call.name,
                        dict(function_call.args),
                        confirm_callback=self.confirm_callback,
                        minimize_callback=self.minimize_callback,
                        tool_callback=tool_callback or self.tool_callback,
                    )
                tool_results.append(types.Part(
                    function_response=types.FunctionResponse(
                        name=function_call.name,
                        response={"result": result}
                    )
                ))

            messages.append(types.Content(role="user", parts=tool_results))
            self.history = list(messages)

        return "Agent loop limit reached."

    def clear_memory(self):
        """Clear conversation history."""
        self.history = []


# Backwards-compatibility alias
LeoAgent = HorowaAgent