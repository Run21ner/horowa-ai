"""
providers.py — AI provider adapters
Supports: Gemini, OpenAI (ChatGPT), Anthropic (Claude)
"""

import json
import requests
from manager import PLUGINS_DIR


def _cancelled(cancel_check, sid):
    return bool(sid is not None and cancel_check and cancel_check(sid))


def _stopped_response(text=""):
    text = (text or "").strip()
    return f"{text}\n\n*(stopped)*" if text else "*(stopped)*"


# ═══════════════════════════════════════════════════════════════
#  GEMINI PROVIDER
# ═══════════════════════════════════════════════════════════════

class GeminiProvider:
    NAME = "gemini"

    def __init__(self, api_key, model, system_prompt, tool_callback=None):
        from google import genai
        self.client        = genai.Client(api_key=api_key)
        self.model         = model
        self.system_prompt = system_prompt
        self.tool_callback = tool_callback
        self._agent        = None

    def init_agent(self, api_key, model, system_prompt,
                   confirm_cb, minimize_cb, speech_cb, tool_callback=None):
        from .agent_tools import HorowaAgent
        self._agent = HorowaAgent(
            api_key=api_key,
            model_name=model,
            system_prompt=system_prompt,
            confirm_callback=confirm_cb,
            minimize_callback=minimize_cb,
            speech_callback=speech_cb,
            gemini_client=self.client,
            tool_callback=tool_callback or self.tool_callback,
        )

    def chat(self, query, extra_context="", temperature=0.7,
             stream_callback=None, tool_callback=None, cancel_check=None, sid=None):
        if self._agent:
            self._agent.model_name = self.model
            return self._agent.run(
                query, extra_context=extra_context, temperature=temperature,
                stream_callback=stream_callback,
                tool_callback=tool_callback or self.tool_callback,
                cancel_check=cancel_check,
                sid=sid,
            )
        if _cancelled(cancel_check, sid):
            return _stopped_response()
        from google.genai import types
        system_prompt = "\n\n".join(
            part for part in (self.system_prompt, extra_context) if part
        )
        stream = self.client.models.generate_content_stream(
            model=self.model,
            contents=f"{system_prompt}\n\nUser: {query}",
            config=types.GenerateContentConfig(temperature=temperature),
        )
        full_text = ""
        for chunk in stream:
            if _cancelled(cancel_check, sid):
                return _stopped_response(full_text)
            try:
                token = chunk.text or ""
            except (AttributeError, ValueError):
                token = ""
            if token:
                full_text += token
                if stream_callback:
                    stream_callback(token)
        if _cancelled(cancel_check, sid):
            return _stopped_response(full_text)
        return full_text

    def clear_memory(self):
        if self._agent: 
            self._agent.clear_memory()

    @staticmethod
    def fetch_models(api_key):
        try:
            from google import genai
            c = genai.Client(api_key=api_key)
            models = []
            for m in c.models.list():
                actions = getattr(m, "supported_actions", None) or \
                          getattr(m, "supported_generation_methods", [])
                if "generateContent" in actions:
                    name = m.name.replace("models/", "")
                    models.append(name)
            return sorted(models) if models else [
                "gemini-2.5-flash", "gemini-2.5-pro"
            ]
        except Exception as e:
            print(f"[GEMINI MODELS] {e}")
            return ["gemini-2.5-flash", "gemini-2.5-pro"]


# ═══════════════════════════════════════════════════════════════
#  OPENAI PROVIDER
# ═══════════════════════════════════════════════════════════════

class OpenAIProvider:
    NAME = "openai"

    def __init__(self, api_key, model, system_prompt, confirm_callback=None,
                 tool_callback=None, api_connect_timeout=60,
                 api_read_timeout=3600):
        self.api_key       = api_key
        self.model         = model
        self.system_prompt = system_prompt
        self.confirm_callback = confirm_callback
        self.tool_callback = tool_callback
        self.api_connect_timeout = api_connect_timeout
        self.api_read_timeout = api_read_timeout
        self._history      = []

    def _tools_payload(self):
        from .agent_tools import generate_json_schema_tools
        tools = generate_json_schema_tools(getattr(self, "allowed_tools", None))
        if not tools:
            return None
        return [{"type": "function", "function": t} for t in tools]

    def chat(self, query, extra_context="", temperature=0.7,
             stream_callback=None, tool_callback=None, cancel_check=None, sid=None):
        from .agent_tools import execute_tool

        previous_history = list(self._history)
        self._history.append({"role": "user", "content": query})
        system_prompt = "\n\n".join(
            part for part in (self.system_prompt, extra_context) if part
        )
        messages = [{"role": "system", "content": system_prompt}] + self._history
        tools = self._tools_payload()

        def stopped_response(text):
            self._history = previous_history + [{"role": "user", "content": query}]
            if text:
                self._history.append({"role": "assistant", "content": text})
            self._history = self._history[-40:]
            return _stopped_response(text)

        try:
            for _ in range(getattr(self, "max_iterations", 6)):
                if _cancelled(cancel_check, sid):
                    return stopped_response("")
                payload = {
                    "model": self.model,
                    "messages": messages,
                    "stream": True,
                    "temperature": temperature,
                }
                if tools:
                    payload["tools"] = tools

                full_text = ""
                tool_calls = {}
                with requests.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    },
                    json=payload,
                    stream=True,
                    timeout=(self.api_connect_timeout, self.api_read_timeout)
                ) as resp:
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if _cancelled(cancel_check, sid):
                            return stopped_response(full_text)
                        if not line:
                            continue
                        if isinstance(line, bytes):
                            if not line.startswith(b"data: "):
                                continue
                            raw = line[6:]
                            done_marker = b"[DONE]"
                        else:
                            if not line.startswith("data: "):
                                continue
                            raw = line[6:]
                            done_marker = "[DONE]"
                        if raw == done_marker:
                            break
                        chunk = json.loads(raw)
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta", {})

                        token = delta.get("content") or ""
                        if token:
                            full_text += token
                            if stream_callback:
                                stream_callback(token)

                        for tool_call in delta.get("tool_calls") or []:
                            index = tool_call["index"]
                            entry = tool_calls.setdefault(
                                index, {"id": "", "name": "", "arguments": ""}
                            )
                            if tool_call.get("id"):
                                entry["id"] = tool_call["id"]
                            function = tool_call.get("function", {})
                            if function.get("name"):
                                entry["name"] = function["name"]
                            if function.get("arguments"):
                                entry["arguments"] += function["arguments"]

                if _cancelled(cancel_check, sid):
                    return stopped_response(full_text)

                if not tool_calls:
                    self._history.append({"role": "assistant", "content": full_text})
                    if len(self._history) > 40:
                        self._history = self._history[-40:]
                    return full_text

                assistant_msg = {
                    "role": "assistant",
                    "content": full_text or None,
                    "tool_calls": [
                        {
                            "id": call["id"],
                            "type": "function",
                            "function": {
                                "name": call["name"],
                                "arguments": call["arguments"],
                            },
                        }
                        for _, call in sorted(tool_calls.items())
                    ],
                }
                messages.append(assistant_msg)
                self._history.append(assistant_msg)

                for _, call in sorted(tool_calls.items()):
                    if _cancelled(cancel_check, sid):
                        return stopped_response(full_text)
                    try:
                        args = json.loads(call["arguments"] or "{}")
                    except (TypeError, ValueError):
                        args = {}
                    allowed = getattr(self, "allowed_tools", None)
                    if allowed is not None and call["name"] not in allowed:
                        result = f"Tool not allowed for this subagent: {call['name']}"
                    else:
                        executor = getattr(self, "tool_executor", None) or execute_tool
                        result = executor(
                            call["name"], args,
                            confirm_callback=self.confirm_callback,
                            tool_callback=tool_callback or self.tool_callback,
                        )
                    tool_msg = {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": str(result),
                    }
                    messages.append(tool_msg)
                    self._history.append(tool_msg)

            return "Agent loop limit reached."
        except Exception as e:
            self._history = previous_history
            return f"OpenAI error: {e}"

    def clear_memory(self):
        self._history = []

    @staticmethod
    def fetch_models(api_key):
        try:
            resp = requests.get(
                "https://api.openai.com/v1/models",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=8
            )
            resp.raise_for_status()
            ids = [m["id"] for m in resp.json()["data"]
                   if "gpt" in m["id"].lower()]
            return sorted(ids, reverse=True)
        except Exception as e:
            print(f"[OPENAI MODELS] {e}")
            return ["gpt-4.1", "gpt-4.1-mini", "gpt-4.1-nano"]


# ═══════════════════════════════════════════════════════════════
#  ANTHROPIC PROVIDER
# ═══════════════════════════════════════════════════════════════

class AnthropicProvider:
    NAME = "anthropic"

    def __init__(self, api_key, model, system_prompt, confirm_callback=None,
                 tool_callback=None, api_connect_timeout=60,
                 api_read_timeout=3600, max_tokens=8192):
        self.api_key       = api_key
        self.model         = model
        self.system_prompt = system_prompt
        self.confirm_callback = confirm_callback
        self.tool_callback = tool_callback
        self.api_connect_timeout = api_connect_timeout
        self.api_read_timeout = api_read_timeout
        self.max_tokens = max_tokens
        self._history      = []

    def _tools_payload(self):
        from .agent_tools import generate_json_schema_tools
        tools = generate_json_schema_tools(getattr(self, "allowed_tools", None))
        if not tools:
            return None
        return [
            {"name": t["name"], "description": t["description"], "input_schema": t["parameters"]}
            for t in tools
        ]

    def chat(self, query, extra_context="", temperature=0.7,
             stream_callback=None, tool_callback=None, cancel_check=None, sid=None):
        from .agent_tools import execute_tool

        previous_history = list(self._history)
        self._history.append({"role": "user", "content": query})
        if len(self._history) > 40:
            self._history = self._history[-40:]
        tools = self._tools_payload()
        system_prompt = "\n\n".join(
            part for part in (self.system_prompt, extra_context) if part
        )

        def stopped_response(text):
            if text:
                self._history.append({"role": "assistant", "content": text})
            else:
                self._history = previous_history
            return _stopped_response(text)

        try:
            for _ in range(getattr(self, "max_iterations", 6)):
                if _cancelled(cancel_check, sid):
                    return stopped_response("")
                payload = {
                    "model": self.model,
                    "max_tokens": self.max_tokens,
                    "temperature": temperature,
                    "system": system_prompt,
                    "messages": self._history,
                    "stream": True,
                }
                if tools:
                    payload["tools"] = tools

                full_text = ""
                tool_use_blocks = {}
                current_block_idx = None
                with requests.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": self.api_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json=payload,
                    stream=True,
                    timeout=(self.api_connect_timeout, self.api_read_timeout),
                ) as resp:
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if _cancelled(cancel_check, sid):
                            return stopped_response(full_text)
                        if not line:
                            continue
                        if isinstance(line, bytes):
                            line = line.decode("utf-8", errors="replace")
                        if not line.startswith("data: "):
                            continue
                        event = json.loads(line[6:])
                        event_type = event.get("type")

                        if event_type == "content_block_start":
                            block = event["content_block"]
                            current_block_idx = event["index"]
                            if block.get("type") == "tool_use":
                                tool_use_blocks[current_block_idx] = {
                                    "id": block["id"],
                                    "name": block["name"],
                                    "input_json": "",
                                }
                        elif event_type == "content_block_delta":
                            delta = event["delta"]
                            if delta.get("type") == "text_delta":
                                token = delta.get("text", "")
                                full_text += token
                                if stream_callback:
                                    stream_callback(token)
                            elif delta.get("type") == "input_json_delta":
                                block_idx = event.get("index", current_block_idx)
                                block = tool_use_blocks.get(block_idx)
                                if block:
                                    block["input_json"] += delta.get("partial_json", "")

                if _cancelled(cancel_check, sid):
                    return stopped_response(full_text)

                if not tool_use_blocks:
                    self._history.append({"role": "assistant", "content": full_text})
                    if len(self._history) > 40:
                        self._history = self._history[-40:]
                    return full_text

                content_blocks = []
                if full_text:
                    content_blocks.append({"type": "text", "text": full_text})
                tool_results = []
                for block in tool_use_blocks.values():
                    if _cancelled(cancel_check, sid):
                        return stopped_response(full_text)
                    try:
                        args = json.loads(block["input_json"] or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    if not isinstance(args, dict):
                        args = {}
                    content_blocks.append({
                        "type": "tool_use",
                        "id": block["id"],
                        "name": block["name"],
                        "input": args,
                    })
                    allowed = getattr(self, "allowed_tools", None)
                    if allowed is not None and block["name"] not in allowed:
                        result = f"Tool not allowed for this subagent: {block['name']}"
                    else:
                        executor = getattr(self, "tool_executor", None) or execute_tool
                        result = executor(
                            block["name"], args,
                            confirm_callback=self.confirm_callback,
                            tool_callback=tool_callback or self.tool_callback,
                        )
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block["id"],
                        "content": str(result),
                    })
                self._history.append({"role": "assistant", "content": content_blocks})
                self._history.append({"role": "user", "content": tool_results})
                if len(self._history) > 40:
                    self._history = self._history[-40:]

            return "Agent loop limit reached."
        except Exception as e:
            self._history = previous_history
            return f"Anthropic error: {e}"

    def clear_memory(self):
        self._history = []

    @staticmethod
    def fetch_models(api_key):
        try:
            resp = requests.get(
                "https://api.anthropic.com/v1/models",
                headers={
                    "x-api-key":        api_key,
                    "anthropic-version": "2023-06-01"
                },
                timeout=8
            )
            resp.raise_for_status()
            return [m["id"] for m in resp.json().get("data", [])]
        except Exception as e:
            print(f"[ANTHROPIC MODELS] {e}")
            return ["claude-sonnet-4-5", "claude-opus-4-5", "claude-haiku-4-5"]


# ═══════════════════════════════════════════════════════════════
#  PROVIDER MAP
# ═══════════════════════════════════════════════════════════════

PROVIDER_MAP = {
    "gemini":    GeminiProvider,
    "openai":    OpenAIProvider,
    "anthropic": AnthropicProvider,
}