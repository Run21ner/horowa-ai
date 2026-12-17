"""
core.py — HOROWA AI core logic and command pipeline
"""

import os
import re
import time
import threading
import requests
import json

from manager import (
    load_config, save_config, PLUGINS_DIR, MEMORY_DIR,
    get_speech, get_mic
)
from .agent_tools import execute_tool
from .skills_handler import discover_skills
from .md_skills import (
    discover_md_skills, find_skill_by_slash, find_skill_by_keyword
)
from .providers import PROVIDER_MAP


def _post_chat(url, payload, connect_timeout=60, read_timeout=3600):
    timeout = (connect_timeout, read_timeout)
    r = requests.post(f"{url}/api/chat", json=payload, stream=True, timeout=timeout)
    if r.status_code == 400 and "think" in payload and "does not support thinking" in r.text:
        r.close()
        payload.pop("think")
        r = requests.post(f"{url}/api/chat", json=payload, stream=True, timeout=timeout)
    return r


# ═══════════════════════════════════════════════════════════════
#  HOROWA CORE
# ═══════════════════════════════════════════════════════════════

class HorowaCore:
    def __init__(self, gui_callback, amplitude_callback=None,
                 hotword_callback=None, stream_callback=None,
                 confirm_callback=None, minimize_callback=None,
                 thinking_callback=None, tool_callback=None,
                 cancel_check=None):
        self.gui_callback     = gui_callback
        self.stream_callback  = stream_callback
        self.thinking_callback = thinking_callback
        self.tool_callback    = tool_callback
        self.confirm_callback = confirm_callback
        self.minimize_callback= minimize_callback
        self.cancel_check     = cancel_check or (lambda sid: False)
        self.mode             = "OFFLINE"
        self._streaming_completed = False
        self.last_usage = None
        self._context_by_chat = {}

        self.config = self._read_config()

        # TTS
        HorowaSpeech = get_speech()
        self.speech = HorowaSpeech()

        self.mic = None
        if self.config.get("hotword_enabled", True):
            HorowaMic = get_mic()
            self.mic = HorowaMic(
                gui_callback=gui_callback,
                amplitude_callback=amplitude_callback,
                hotword_callback=hotword_callback
            )

        # Skills
        discover_skills()
        discover_md_skills()
        self._static_context = self._load_static_context()

        # Online provider
        self._provider = None
        self._init_provider()

        # Offline model
        self.offline_model = self.config.get("ollama_model", "")

    # ── Config ────────────────────────────────────────────────

    def _read_config(self):
        return load_config()

    def _save_config(self, cfg):
        save_config(cfg)

    def _load_static_context(self):
        parts = []
        for fname in ("me.md", "memory.md"):
            path = os.path.join(MEMORY_DIR, fname)
            if os.path.exists(path):
                try:
                    with open(path, encoding="utf-8") as f:
                        parts.append(f.read()[:3000])
                except OSError:
                    continue
        parts.append(
            "Task tracking: For work with three or more steps, use task_create to record "
            "the steps, task_update to maintain statuses and dependencies, and task_list "
            "or task_get to review progress."
        )
        return "\n\n".join(parts)

    # ── Provider init ─────────────────────────────────────────

    def _init_provider(self):
        cfg      = self._read_config()
        provider = cfg.get("online_provider", "gemini")
        apis     = cfg.get("api_keys", {})
        api_key  = apis.get(provider, "")

        # fallback: read legacy api.txt for gemini
        if not api_key and provider == "gemini" and os.path.exists("api.txt"):
            with open("api.txt") as f:
                api_key = f.read().strip()

        model         = cfg.get("online_model") or self._default_model(provider)
        model_key = f"{provider}:{model}"
        online_cfg = cfg.get("online_model_configs", {}).get(model_key, {})
        system_prompt = online_cfg.get("system_prompt") or cfg.get("online_system_prompt", "")
        try:
            self.online_temperature = min(1.0, max(0.0, float(online_cfg.get("temperature", 0.7))))
        except (TypeError, ValueError):
            self.online_temperature = 0.7

        cls = PROVIDER_MAP.get(provider, PROVIDER_MAP["gemini"])
        try:
            try:
                provider_kwargs = {
                    "confirm_callback": self.confirm_callback,
                    "tool_callback": self.tool_callback,
                }
                if provider in ("openai", "anthropic"):
                    provider_kwargs["api_connect_timeout"] = int(
                        cfg.get("api_connect_timeout", 60)
                    )
                    provider_kwargs["api_read_timeout"] = int(
                        cfg.get("api_read_timeout", 3600)
                    )
                if provider == "anthropic":
                    provider_kwargs["max_tokens"] = int(
                        online_cfg.get("max_tokens", 8192)
                    )
                self._provider = cls(api_key, model, system_prompt,
                                     **provider_kwargs)
            except TypeError:
                # GeminiProvider doesn't take confirm_callback directly —
                # it wires approval through init_agent() below instead.
                self._provider = cls(
                    api_key, model, system_prompt,
                    tool_callback=self.tool_callback
                )
            if provider == "gemini":
                self._provider.init_agent(
                    api_key, model, system_prompt,
                    self.confirm_callback,
                    self.minimize_callback,
                    self.speech.speak,
                    tool_callback=self.tool_callback,
                )
            print(f"[PROVIDER] {provider} / {model}")
        except Exception as e:
            print(f"[PROVIDER ERROR] {e}")
            self._provider = None

    def _default_model(self, provider):
        defaults = {
            "gemini": "gemini-2.5-flash",
            "openai": "gpt-4.1-mini",
            "anthropic": "claude-sonnet-4-5",
        }
        cfg = self._read_config()
        api_key = cfg.get("api_keys", {}).get(provider, "")
        cls = PROVIDER_MAP.get(provider)
        if api_key and cls:
            models = cls.fetch_models(api_key)
            preferred = defaults.get(provider)
            if preferred in models:
                return preferred
            if models:
                return models[0]
        return defaults.get(provider, "")

    def reload_provider(self):
        """Call after saving API settings to hot-swap the provider."""
        self.config = self._read_config()
        self._init_provider()

    # ── Mic proxy properties ──────────────────────────────────

    @property
    def mic_active(self):
        return bool(self.mic and self.mic.active)

    @mic_active.setter
    def mic_active(self, v):
        if self.mic:
            self.mic.active = v

    @property
    def hotword_active(self):
        return bool(self.mic and self.mic.hotword_active)

    @hotword_active.setter
    def hotword_active(self, v):
        if self.mic:
            self.mic.hotword_active = v

    def start_mic(self):
        if self.mic:
            self.mic.start()

    def restore_history(self, saved_messages, chat_id=None):
        messages = [
            {"role": item["role"], "content": item.get("content", "")}
            for item in (saved_messages or [])
            if item.get("role") in ("user", "assistant")
        ][-40:]
        if chat_id:
            context = self._context_by_chat.setdefault(chat_id, {})
            context["history"] = messages
            context["history_override"] = True
        cfg = self._read_config()
        model = cfg.get("ollama_model", "") or self.offline_model
        system_prompt = cfg.get("model_configs", {}).get(model, {}).get("system_prompt", "")
        self._ollama_history = [{"role": "system", "content": system_prompt}, *messages]
        if self._provider:
            self._provider.clear_memory()
            if hasattr(self._provider, "_history"):
                self._provider._history = list(messages)
            elif getattr(self._provider, "_agent", None):
                from google.genai import types
                self._provider._agent.history = [
                    types.Content(
                        role="user" if item["role"] == "user" else "model",
                        parts=[types.Part(text=item["content"])],
                    )
                    for item in messages
                ]

    # ── Speech proxy ──────────────────────────────────────────

    def add_to_speech(self, text):
        self.speech.speak(text)

    def interrupt_speech(self):
        self.speech.interrupt()

    # ── Ollama streaming ──────────────────────────────────────

    def _is_cancelled(self, sid):
        cancel_check = getattr(self, "cancel_check", lambda sid: False)
        return bool(sid is not None and cancel_check(sid))

    def _ollama_stream(self, query, speaker_on=True, extra_context="", sid=None,
                       context_chat_id=None):
        self.last_usage = None
        cfg   = self._read_config()
        model = cfg.get("ollama_model", "") or self.offline_model
        if not model:
            return "No offline model configured. Set one in Settings → Local Model."

        url        = cfg.get("ollama_url", "http://localhost:11434")
        connect_timeout = int(cfg.get("api_connect_timeout", 60))
        read_timeout = int(cfg.get("api_read_timeout", 3600))
        model_cfg  = cfg.get("model_configs", {}).get(model, {})
        sys_prompt = model_cfg.get("system_prompt", "")
        if extra_context:
            sys_prompt = "\n\n".join(part for part in (sys_prompt, extra_context) if part)
        tools_enabled = model_cfg.get("tools_enabled", False)
        thinking_enabled = model_cfg.get("thinking_enabled", False)

        from .agent_tools import generate_json_schema_tools

        messages = list(getattr(self, "_ollama_history", None) or [])
        if not messages:
            messages = [{"role": "system", "content": sys_prompt}]
        messages.append({"role": "user", "content": query})

        tools_payload = None
        if tools_enabled:
            raw_tools = generate_json_schema_tools()
            if raw_tools:
                tools_payload = [{"type": "function", "function": tool} for tool in raw_tools]

        stop = [s.strip() for s in str(model_cfg.get("stop_sequences", "")).split(",") if s.strip()]

        options = {
            "temperature":    model_cfg.get("temperature",    0.7),
            "top_p":          model_cfg.get("top_p",          0.9),
            "top_k":          model_cfg.get("top_k",          40),
            "repeat_penalty": model_cfg.get("repeat_penalty", 1.1),
            "num_ctx":        model_cfg.get("context_length", 4096),
            "num_gpu":        model_cfg.get("num_gpu_layers", -1),
            "num_thread":     model_cfg.get("num_threads",    4),
            "seed":           model_cfg.get("seed",           -1),
            "num_predict":    model_cfg.get("max_tokens",     -1),
            "num_batch":      model_cfg.get("batch_size",     512),
        }
        if stop:
            options["stop"] = stop
        keep_alive = model_cfg.get("keep_alive", "5m")

        full_text = ""
        sentence_end = re.compile(r'([.!?]+)\s')
        thinking_callback = getattr(self, "thinking_callback", None)

        def stopped_response(assistant_content=""):
            text = full_text.strip()
            if assistant_content.strip():
                messages.append({"role": "assistant", "content": assistant_content})
                self._ollama_history = messages[-40:]
            self._streaming_completed = True
            return f"{text}\n\n*(stopped)*" if text else "*(stopped)*"

        try:
            for _ in range(6):
                if self._is_cancelled(sid):
                    return stopped_response()
                payload = {
                    "model": model, "messages": messages, "stream": True,
                    "options": options, "keep_alive": keep_alive,
                }
                if thinking_enabled:
                    payload["think"] = True
                if tools_payload:
                    payload["tools"] = tools_payload

                sentence_buf = ""
                thinking_buf = ""
                assistant_msg = {"role": "assistant", "content": ""}
                tool_calls_seen = []

                with _post_chat(
                    url, payload, connect_timeout=connect_timeout,
                    read_timeout=read_timeout,
                ) as resp:
                    if resp.status_code != 200:
                        return f"Ollama error {resp.status_code}: {resp.text[:200]}"
                    for raw_line in resp.iter_lines():
                        if self._is_cancelled(sid):
                            return stopped_response(assistant_msg["content"])
                        if not raw_line:
                            continue
                        try:
                            chunk = json.loads(raw_line)
                        except (TypeError, ValueError):
                            continue

                        msg = chunk.get("message", {})
                        thought = msg.get("thinking", "")
                        if thought and thinking_callback:
                            thinking_buf += thought
                            thinking_callback(thought, final=False)

                        token = msg.get("content", "")
                        if token:
                            full_text += token
                            assistant_msg["content"] += token
                            sentence_buf += token
                            if self.stream_callback:
                                self.stream_callback(token)
                            if speaker_on:
                                while True:
                                    match = sentence_end.search(sentence_buf)
                                    if not match:
                                        break
                                    self.speech.speak(sentence_buf[:match.end()].strip())
                                    sentence_buf = sentence_buf[match.end():]

                        if msg.get("tool_calls"):
                            tool_calls_seen.extend(msg["tool_calls"])

                        if chunk.get("done"):
                            prompt_count = chunk.get("prompt_eval_count")
                            eval_count = chunk.get("eval_count")
                            if isinstance(prompt_count, int) and isinstance(eval_count, int):
                                self.last_usage = {
                                    "prompt_eval_count": prompt_count,
                                    "eval_count": eval_count,
                                    "chat_id": context_chat_id,
                                }
                            if thinking_buf and thinking_callback:
                                thinking_callback("", final=True)
                            break

                if self._is_cancelled(sid):
                    return stopped_response(assistant_msg["content"])

                if not tool_calls_seen:
                    messages.append(assistant_msg)
                    self._ollama_history = messages[-40:]
                    if speaker_on and sentence_buf.strip():
                        self.speech.speak(sentence_buf.strip())
                    self._streaming_completed = True
                    return full_text.strip()

                messages.append({
                    "role": "assistant",
                    "content": assistant_msg["content"],
                    "tool_calls": tool_calls_seen,
                })
                for call in tool_calls_seen:
                    if self._is_cancelled(sid):
                        return stopped_response()
                    fn = call.get("function", {})
                    args = fn.get("arguments", {})
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except (TypeError, ValueError):
                            args = {}
                    result = execute_tool(
                        fn.get("name"), args,
                        confirm_callback=self.confirm_callback,
                        minimize_callback=self.minimize_callback,
                        tool_callback=self.tool_callback,
                    )
                    messages.append({"role": "tool", "content": str(result)})

            return "Agent loop limit reached."

        except requests.exceptions.ConnectionError:
            return "Ollama not running. Start it with: ollama serve"
        except Exception as e:
            return f"Ollama stream error: {e}"

    # ── Online AI response ────────────────────────────────────

    def get_ai_response(self, query, speaker_on=True, extra_context="", sid=None,
                        context_chat_id=None):
        if self.mode == "ONLINE" and self._provider is None:
            self._init_provider()
        from .subagents import get_parent_context, use_parent_context

        parent_ctx = dict(get_parent_context() or {})
        parent_ctx.update({
            "provider": self._provider if self.mode == "ONLINE" else None,
            "confirm_callback": self.confirm_callback,
            "minimize_callback": self.minimize_callback,
            "tool_callback": self.tool_callback,
            "cancel_check": self.cancel_check,
            "sid": sid,
            "extra_context": extra_context,
            "temperature": getattr(self, "online_temperature", 0.7),
        })
        if self.mode != "ONLINE":
            cfg = self._read_config()
            model = cfg.get("ollama_model", "") or self.offline_model
            model_cfg = cfg.get("model_configs", {}).get(model, {})
            stop = [
                item.strip()
                for item in str(model_cfg.get("stop_sequences", "")).split(",")
                if item.strip()
            ]
            ollama_options = {
                "temperature": model_cfg.get("temperature", 0.7),
                "top_p": model_cfg.get("top_p", 0.9),
                "top_k": model_cfg.get("top_k", 40),
                "repeat_penalty": model_cfg.get("repeat_penalty", 1.1),
                "num_ctx": model_cfg.get("context_length", 4096),
                "num_gpu": model_cfg.get("num_gpu_layers", -1),
                "num_thread": model_cfg.get("num_threads", 4),
                "seed": model_cfg.get("seed", -1),
                "num_predict": model_cfg.get("max_tokens", -1),
                "num_batch": model_cfg.get("batch_size", 512),
            }
            if stop:
                ollama_options["stop"] = stop
            parent_ctx["ollama"] = {
                "model": model,
                "url": cfg.get("ollama_url", "http://localhost:11434"),
                "system_prompt": "\n\n".join(
                    part for part in (
                        model_cfg.get("system_prompt", ""),
                        extra_context,
                    ) if part
                ),
                "tools_enabled": model_cfg.get("tools_enabled", False),
                "thinking_enabled": model_cfg.get("thinking_enabled", False),
                "options": ollama_options,
                "keep_alive": model_cfg.get("keep_alive", "5m"),
                "connect_timeout": cfg.get("api_connect_timeout", 60),
                "read_timeout": cfg.get("api_read_timeout", 3600),
            }
        else:
            parent_ctx["ollama"] = None
        try:
            with use_parent_context(parent_ctx):
                if self.mode == "ONLINE":
                    if not self._provider:
                        return "No online provider configured. Add an API key in Settings → API."
                    return self._provider.chat(
                        query,
                        extra_context=extra_context,
                        temperature=self.online_temperature,
                        stream_callback=self.stream_callback,
                        tool_callback=self.tool_callback,
                        sid=sid,
                        cancel_check=self.cancel_check,
                    )
                return self._ollama_stream(
                    query, speaker_on=speaker_on, extra_context=extra_context,
                    sid=sid, context_chat_id=context_chat_id,
                )
        except Exception as e:
            return f"AI error: {e}"

    # ── Fast path ─────────────────────────────────────────────

    def _fast_path(self, query):
        lower = query.lower().strip()

        def run_tool(name, args, **kwargs):
            kwargs.setdefault("tool_callback", self.tool_callback)
            return execute_tool(name, args, **kwargs)

        vol_match = (re.search(r'volume\s+(?:to\s+)?(\d{1,3})', lower) or
                     re.search(r'(?:set|turn)\s+(?:the\s+)?volume\s+(?:to\s+)?(\d{1,3})', lower))
        if vol_match:
            level = max(0, min(100, int(vol_match.group(1))))
            run_tool("set_volume", {"level": level})
            return f"Audio fidelity locked at {level} percent."

        if lower in ("mute","mute volume","silence"):
            run_tool("set_volume", {"level": 0}); return "System muted."
        if lower in ("new tab","open tab","tab"):
            run_tool("browser_control", {"action":"new_tab"}); return "New tab opened."
        if lower in ("new window","open window","window"):
            run_tool("browser_control", {"action":"new_window"}); return "New window opened."
        if lower in ("close tab","close this tab"):
            run_tool("browser_control", {"action":"close_tab"}); return "Tab closed."
        if lower in ("refresh","reload"):
            run_tool("browser_control", {"action":"refresh"}); return "Page refreshed."
        if lower in ("clear memory", "forget everything", "reset memory"):
            if self._provider: self._provider.clear_memory()
            self._ollama_history = []
            return "Memory cleared. Starting fresh."
        if "battery"  in lower: return run_tool("get_system_info", {"info_type":"battery"})
        if "cpu"      in lower or "processor" in lower:
            return run_tool("get_system_info", {"info_type":"cpu"})
        if "ram"      in lower or "memory" in lower:
            return run_tool("get_system_info", {"info_type":"ram"})
        if "disk"     in lower or "storage" in lower or "drive" in lower:
            return run_tool("get_system_info", {"info_type":"disk"})

        return None

    # ── Command pipeline ──────────────────────────────────────

    def process_command(self, query, speaker_on=True, sid=None, options=None):
        self.interrupt_speech()
        lower = query.lower()
        options = dict(options or {})
        context_chat_id = options.get("context_chat_id")
        self.last_usage = None
        if context_chat_id:
            context = self._context_by_chat.setdefault(context_chat_id, {})
            context.update({"skill": "", "options": options})

        if "switch to online" in lower:
            self.mode = "ONLINE"
            cfg   = self._read_config()
            pname = cfg.get("online_provider", "gemini")
            model = cfg.get("online_model") or self._default_model(pname)
            return f"Neural link established. {pname.title()} / {model} active."
        if "switch to offline" in lower:
            self.mode = "OFFLINE"
            return f"Satellite link severed. Offline model: {self.offline_model or 'not set'}."
        if "hey horowa" in lower:
            return None

        fast = self._fast_path(query)
        if fast: return fast

        skill, query = find_skill_by_slash(query)
        if not skill:
            skill = find_skill_by_keyword(query)

        if context_chat_id:
            self._context_by_chat[context_chat_id].update({
                "skill": skill.get("body", "") if skill else "",
                "options": options,
            })

        context_parts = []
        if skill:
            context_parts.append(skill["body"])
        if self._static_context:
            context_parts.append(self._static_context)
        if options:
            from .chat_options import build_context
            option_context = build_context(options)
            if option_context:
                context_parts.append(option_context)
        extra_context = "\n\n".join(context_parts)

        response = self.get_ai_response(
            query, speaker_on=speaker_on, extra_context=extra_context,
            sid=sid, context_chat_id=context_chat_id,
        )
        if context_chat_id:
            context = self._context_by_chat[context_chat_id]
            context["history"] = self._provider_context_history()
            context["history_override"] = True
        return response

    def _provider_context_history(self):
        source = getattr(self, "_ollama_history", [])
        if self.mode == "ONLINE" and self._provider:
            source = getattr(self._provider, "_history", None)
            if source is None:
                agent = getattr(self._provider, "_agent", None)
                source = getattr(agent, "history", []) if agent else []

        messages = []
        for item in source or []:
            if isinstance(item, dict):
                role = item.get("role")
                content = item.get("content", "")
                if isinstance(content, list):
                    content = " ".join(
                        str(part.get("text", "")) if isinstance(part, dict) else str(part)
                        for part in content
                    )
            else:
                role = getattr(item, "role", None)
                parts = getattr(item, "parts", []) or []
                content = " ".join(str(getattr(part, "text", "") or "") for part in parts)
            role = "assistant" if role in ("assistant", "model") else role
            if role in ("user", "assistant"):
                messages.append({"role": role, "content": str(content)})
        return messages[-40:]