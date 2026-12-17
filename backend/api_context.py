"""Context-window usage estimates and Ollama's exact last-response usage."""

import json
import os

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from core.chat_options import build_context
from manager import MEMORY_DIR, load_chat, load_config
from . import state

router = APIRouter(prefix="/api/context", tags=["context"])

_ONLINE_DEFAULTS = {
    "gemini": 1_000_000,
    "openai": 128_000,
    "anthropic": 200_000,
}


def estimate_tokens(text):
    return (len(text or "") + 3) // 4


def _positive_int(value, fallback):
    try:
        value = int(value)
        return value if value > 0 else fallback
    except (TypeError, ValueError):
        return fallback


def _memory_context(core):
    if core is not None:
        return getattr(core, "_static_context", "")
    parts = []
    for name in ("me.md", "memory.md"):
        path = os.path.join(MEMORY_DIR, name)
        try:
            with open(path, encoding="utf-8") as source:
                parts.append(source.read()[:3000])
        except FileNotFoundError:
            continue
        except OSError:
            continue
    return "\n\n".join(parts)


def _scaled_counts(segments, used):
    total = sum(item["tokens"] for item in segments)
    if used <= 0:
        return [0] * len(segments)
    if total <= 0:
        counts = [0] * len(segments)
        counts[-1] = used
        return counts
    scaled = [item["tokens"] * used / total for item in segments]
    counts = [int(value) for value in scaled]
    remainder = used - sum(counts)
    order = sorted(range(len(scaled)), key=lambda i: scaled[i] - counts[i], reverse=True)
    for index in order[:remainder]:
        counts[index] += 1
    return counts


def build_context_usage(chat_id):
    config = load_config()
    mode = state.get_mode()
    core = state.peek_core()
    context = (getattr(core, "_context_by_chat", {}) or {}).get(chat_id, {})
    options = context.get("options", {})
    chat = load_chat(chat_id) if chat_id else None

    if mode == "ONLINE":
        provider = config.get("online_provider", "gemini")
        model = config.get("online_model") or ""
        model_key = f"{provider}:{model}"
        online_config = config.get("online_model_configs", {}).get(model_key, {})
        system_prompt = online_config.get("system_prompt") or config.get("online_system_prompt", "")
        limit = _positive_int(
            online_config.get("context_length"),
            _ONLINE_DEFAULTS.get(provider, 128_000),
        )
    else:
        model = config.get("ollama_model", "") or getattr(core, "offline_model", "")
        model_config = config.get("model_configs", {}).get(model, {})
        system_prompt = model_config.get("system_prompt", "")
        limit = _positive_int(model_config.get("context_length"), 4096)

    memory = _memory_context(core)
    skill = context.get("skill", "")
    if not skill:
        messages = (chat or {}).get("messages", [])
        last_query = next(
            (message.get("content", "") for message in reversed(messages)
             if message.get("role") == "user"),
            "",
        )
        if last_query:
            from core.md_skills import (
                discover_md_skills, find_skill_by_keyword, find_skill_by_slash,
            )
            if core is None:
                discover_md_skills()
            matched, _ = find_skill_by_slash(last_query)
            if not matched:
                matched = find_skill_by_keyword(last_query)
            skill = matched.get("body", "") if matched else ""
    option_context = build_context(options)

    tools_text = ""
    tools_enabled = mode == "ONLINE"
    if mode == "OFFLINE":
        tools_enabled = bool(config.get("model_configs", {}).get(model, {}).get("tools_enabled"))
    if tools_enabled:
        from core.agent_tools import generate_json_schema_tools
        tools_text = json.dumps(generate_json_schema_tools(), ensure_ascii=False, separators=(",", ":"))

    if context.get("history_override"):
        messages = context.get("history", [])[-40:]
    else:
        messages = (chat or {}).get("messages", [])[-40:]
    history_text = "\n".join(
        str(message.get("content", ""))
        for message in messages
        if message.get("role") in ("user", "assistant")
    )

    estimates = [
        {"key": "system_prompt", "label": "System prompt", "tokens": estimate_tokens(system_prompt)},
        {"key": "memory", "label": "Memory", "tokens": estimate_tokens(memory)},
        {"key": "skill", "label": "Skill", "tokens": estimate_tokens(skill)},
        {"key": "tools", "label": "Tools", "tokens": estimate_tokens(tools_text)},
        {"key": "attachments_project", "label": "Attachments & project", "tokens": estimate_tokens(option_context)},
        {"key": "history", "label": "Chat history", "tokens": estimate_tokens(history_text)},
    ]

    usage = getattr(core, "last_usage", None) if core is not None else None
    exact = bool(
        mode == "OFFLINE"
        and usage
        and usage.get("chat_id") == chat_id
        and isinstance(usage.get("prompt_eval_count"), int)
        and isinstance(usage.get("eval_count"), int)
    )
    if exact:
        used = max(0, usage["prompt_eval_count"] + usage["eval_count"])
        for segment, tokens in zip(estimates, _scaled_counts(estimates, used)):
            segment["tokens"] = tokens
    else:
        used = sum(segment["tokens"] for segment in estimates)

    estimates.append({
        "key": "free",
        "label": "Free",
        "tokens": max(0, limit - used),
    })
    return {
        "chat_id": chat_id,
        "limit": limit,
        "used": used,
        "exact": exact,
        "model": model,
        "mode": mode,
        "segments": estimates,
    }


@router.get("")
async def get_context_usage(chat_id: str = ""):
    return await run_in_threadpool(build_context_usage, chat_id)
