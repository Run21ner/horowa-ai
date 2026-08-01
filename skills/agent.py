"""
agent.py — HOROWA AI Agent with tool-calling capabilities
"""

from google import genai
from google.genai import types
from .tools import TOOLS, execute_tool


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