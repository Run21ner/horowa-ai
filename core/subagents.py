import copy
import json
import os
import queue
import re
import threading
import time
from contextlib import contextmanager

import requests
import yaml

from manager import BASE_DIR

AGENTS_DIR = os.path.join(BASE_DIR, "agents_md")
MAX_ITERATIONS = 8
WALL_TIMEOUT_SECONDS = 60
MAX_RESULT_CHARS = 8000
MAX_DEPTH = 1

_parent_context = threading.local()
_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)
_EXPLORE_TOOLS = {
    "grep",
    "project_read",
    "read_file",
    "project_list",
    "web_search",
    "web_search_retrieve",
    "read_webpage",
}


@contextmanager
def use_parent_context(parent_ctx):
    previous = getattr(_parent_context, "value", None)
    _parent_context.value = parent_ctx
    try:
        yield
    finally:
        _parent_context.value = previous


def get_parent_context():
    return getattr(_parent_context, "value", None)


def _load_agent_type(subagent_type):
    if not isinstance(subagent_type, str):
        raise ValueError("Subagent type must be Explore or general-purpose.")
    canonical = {
        "explore": "Explore",
        "general-purpose": "general-purpose",
    }.get(subagent_type.strip().lower())
    if canonical is None:
        raise ValueError(f"Unknown subagent type: {subagent_type}")

    path = os.path.join(AGENTS_DIR, f"{canonical}.md")
    try:
        with open(path, encoding="utf-8") as source:
            raw = source.read()
    except OSError as exc:
        raise ValueError(f"Could not load subagent definition: {exc}") from exc

    match = _FRONTMATTER_RE.match(raw)
    if not match:
        raise ValueError(f"Subagent definition has invalid frontmatter: {canonical}")
    try:
        metadata = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as exc:
        raise ValueError(f"Subagent definition is invalid: {exc}") from exc

    name = metadata.get("name")
    description = metadata.get("description")
    tools = metadata.get("tools")
    iterations = metadata.get("max_iterations", MAX_ITERATIONS)
    if (
        name != canonical
        or not isinstance(description, str)
        or not isinstance(tools, list)
        or any(not isinstance(tool, str) for tool in tools)
        or isinstance(iterations, bool)
        or not isinstance(iterations, int)
        or iterations < 1
    ):
        raise ValueError(f"Subagent definition has invalid fields: {canonical}")

    return {
        "name": name,
        "description": description,
        "tools": tools,
        "max_iterations": min(iterations, MAX_ITERATIONS),
        "instructions": match.group(2).strip(),
    }


def _allowed_tool_names(definition, available):
    configured = set(definition["tools"])
    if definition["name"] == "Explore":
        allowed = configured & _EXPLORE_TOOLS
    elif "*" in configured:
        allowed = set(available)
    else:
        allowed = configured & set(available)
    allowed.discard("agent")
    return allowed & set(available)


def _cancelled(parent_ctx):
    cancel_event = parent_ctx.get("_cancel_event")
    if cancel_event is not None and cancel_event.is_set():
        return True
    if time.monotonic() >= parent_ctx.get("_deadline", float("inf")):
        if cancel_event is not None:
            cancel_event.set()
        return True
    cancel_check = parent_ctx.get("cancel_check")
    sid = parent_ctx.get("sid")
    if cancel_check and sid is not None and cancel_check(sid):
        if cancel_event is not None:
            cancel_event.set()
        return True
    return False


def _tagged_tool_callback(callback, agent_name):
    if callback is None:
        return None

    def emit(event):
        tagged = dict(event or {})
        tagged["subagent"] = True
        tagged["subagent_name"] = agent_name
        callback(tagged)

    return emit


def _confirm_callback(parent_ctx, agent_name):
    confirm = parent_ctx.get("confirm_callback")
    if confirm is None:
        return None

    def request(command, reason):
        if _cancelled(parent_ctx):
            return False
        label = f"From subagent {agent_name}: {reason or 'approval requested'}"
        approved = confirm(command, label)
        return bool(approved and not _cancelled(parent_ctx))

    return request


def _subagent_tool_executor(parent_ctx, agent_name, callback, minimize_callback):
    from .agent_tools import execute_tool

    def execute(name, args, confirm_callback=None, minimize_callback=None,
                tool_callback=None):
        if _cancelled(parent_ctx):
            return "Subagent cancelled before tool execution."
        tool_args = dict(args or {})
        if name == "task_create":
            tool_args["owner"] = f"subagent {agent_name}"
        return execute_tool(
            name,
            tool_args,
            confirm_callback=confirm_callback,
            minimize_callback=minimize_callback or parent_ctx.get("minimize_callback"),
            tool_callback=tool_callback or callback,
        )

    return execute


def _clone_provider(provider, allowed_tools, definition, parent_ctx,
                    confirm_callback, tool_callback, tool_executor):
    clone = copy.copy(provider)
    clone.allowed_tools = set(allowed_tools)
    clone.max_iterations = definition["max_iterations"]
    clone.confirm_callback = confirm_callback
    clone.tool_callback = tool_callback
    clone.tool_executor = tool_executor
    if hasattr(clone, "_history"):
        clone._history = []
    for attribute, limit in (("api_connect_timeout", 5), ("api_read_timeout", 10)):
        value = getattr(clone, attribute, None)
        if isinstance(value, (int, float)):
            setattr(clone, attribute, max(0.1, min(value, limit)))

    if getattr(clone, "NAME", None) == "gemini":
        from .agent_tools import HorowaAgent

        if clone._agent is None:
            clone._agent = HorowaAgent(
                api_key="",
                model_name=clone.model,
                system_prompt=clone.system_prompt,
                confirm_callback=confirm_callback,
                minimize_callback=parent_ctx.get("minimize_callback"),
                gemini_client=clone.client,
                tool_callback=tool_callback,
                allowed_tools=allowed_tools,
                max_iterations=definition["max_iterations"],
                tool_executor=tool_executor,
            )
        else:
            clone._agent = copy.copy(clone._agent)
            clone._agent.history = []
            clone._agent.confirm_callback = confirm_callback
            clone._agent.minimize_callback = parent_ctx.get("minimize_callback")
            clone._agent.tool_callback = tool_callback
            clone._agent.allowed_tools = set(allowed_tools)
            clone._agent.max_iterations = definition["max_iterations"]
            clone._agent.tool_executor = tool_executor
    return clone


def _run_provider(parent_ctx, definition, allowed_tools, prompt, deadline):
    provider = parent_ctx.get("provider")
    if provider is None or not callable(getattr(provider, "chat", None)):
        return "No active provider is available for this subagent."

    cancel_check = lambda _sid: _cancelled(parent_ctx)
    call_sid = parent_ctx.get("sid") or "subagent"
    confirm = _confirm_callback(parent_ctx, definition["name"])
    tool_callback = _tagged_tool_callback(
        parent_ctx.get("tool_callback"), definition["name"]
    )
    tool_executor = _subagent_tool_executor(
        parent_ctx, definition["name"], tool_callback,
        parent_ctx.get("minimize_callback"),
    )
    clone = _clone_provider(
        provider, allowed_tools, definition, parent_ctx,
        confirm, tool_callback, tool_executor,
    )
    extra_context = "\n\n".join(
        part for part in (
            parent_ctx.get("extra_context", ""),
            f"Subagent role: {definition['description']}",
            definition["instructions"],
        ) if part
    )
    result = clone.chat(
        prompt,
        extra_context=extra_context,
        temperature=parent_ctx.get("temperature", 0.7),
        stream_callback=None,
        tool_callback=tool_callback,
        cancel_check=cancel_check,
        sid=call_sid,
    )
    return str(result or "")


def _ollama_payload(config, messages, tools):
    payload = {
        "model": config["model"],
        "messages": messages,
        "stream": False,
        "options": config.get("options", {}),
        "keep_alive": config.get("keep_alive", "5m"),
    }
    if config.get("thinking_enabled"):
        payload["think"] = True
    if tools:
        payload["tools"] = tools
    return payload


def _ollama_request(config, messages, tools, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Subagent time limit reached.")
    timeout = (
        min(float(config.get("connect_timeout", 5)), remaining),
        min(float(config.get("read_timeout", 10)), remaining),
    )
    response = requests.post(
        config["url"].rstrip("/") + "/api/chat",
        json=_ollama_payload(config, messages, tools),
        timeout=timeout,
    )
    return response


def _ollama_single_shot(config, messages, deadline):
    response = _ollama_request(config, messages, None, deadline)
    try:
        if response.status_code != 200:
            return f"Ollama error {response.status_code}: {response.text[:400]}"
        body = response.json()
        return str((body.get("message") or {}).get("content") or "")
    finally:
        response.close()


def _run_ollama(parent_ctx, definition, allowed_tools, prompt, deadline):
    from .agent_tools import execute_tool, generate_json_schema_tools

    config = parent_ctx.get("ollama") or {}
    if not config.get("model") or not config.get("url"):
        return "No configured Ollama model is available for this subagent."
    system_prompt = "\n\n".join(
        part for part in (
            config.get("system_prompt", ""),
            f"Subagent role: {definition['description']}",
            definition["instructions"],
        ) if part
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]
    raw_tools = (
        generate_json_schema_tools(allowed_tools)
        if config.get("tools_enabled")
        else []
    )
    tools = [{"type": "function", "function": item} for item in raw_tools]
    if not tools:
        return _ollama_single_shot(config, messages, deadline)

    confirm = _confirm_callback(parent_ctx, definition["name"])
    tool_callback = _tagged_tool_callback(
        parent_ctx.get("tool_callback"), definition["name"]
    )
    tool_executor = _subagent_tool_executor(
        parent_ctx, definition["name"], tool_callback,
        parent_ctx.get("minimize_callback"),
    )

    for _ in range(definition["max_iterations"]):
        if _cancelled(parent_ctx):
            return "*(stopped)*"
        response = _ollama_request(config, messages, tools, deadline)
        if response.status_code != 200:
            detail = response.text[:400]
            lowered = detail.lower()
            response.close()
            if any(term in lowered for term in (
                "does not support tools", "tool calling is not supported",
                "tools are not supported",
            )):
                return _ollama_single_shot(config, messages, deadline)
            return f"Ollama error {response.status_code}: {detail}"

        try:
            message = (response.json().get("message") or {})
        finally:
            response.close()
        calls = message.get("tool_calls") or []
        if not calls:
            return str(message.get("content") or "")
        messages.append({
            "role": "assistant",
            "content": message.get("content", ""),
            "tool_calls": calls,
        })
        for call in calls:
            if _cancelled(parent_ctx):
                return "*(stopped)*"
            function = call.get("function") or {}
            name = function.get("name")
            args = function.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            if not isinstance(args, dict):
                args = {}
            if name not in allowed_tools:
                result = f"Tool not allowed for this subagent: {name}"
            else:
                result = tool_executor(
                    name,
                    args,
                    confirm_callback=confirm,
                    minimize_callback=parent_ctx.get("minimize_callback"),
                    tool_callback=tool_callback,
                )
            messages.append({"role": "tool", "content": str(result)})
    return "Subagent iteration limit reached."


@contextmanager
def _propagate_thread_context(parent_ctx):
    from core import permissions, projects, tasks
    from backend import ws_handlers

    previous_project = projects.get_active()
    previous_web = permissions.is_web_enabled()
    previous_chat_id = tasks.get_chat_id()
    previous_sid = getattr(ws_handlers._confirm_context, "sid", None)
    projects.set_active(parent_ctx.get("project_path"))
    permissions.set_web_enabled(parent_ctx.get("web_enabled", False))
    tasks.set_chat_id(parent_ctx.get("chat_id"))
    ws_handlers._confirm_context.sid = parent_ctx.get("sid")
    try:
        yield
    finally:
        projects.set_active(previous_project)
        permissions.set_web_enabled(previous_web)
        tasks.set_chat_id(previous_chat_id)
        ws_handlers._confirm_context.sid = previous_sid


def _truncate_result(text):
    if len(text) > MAX_RESULT_CHARS:
        return text[:7976] + "\n... output truncated."
    return text


def run_subagent(subagent_type, prompt, parent_ctx):
    if not isinstance(prompt, str) or not prompt.strip():
        return "Subagent prompt must be a non-empty string."
    if not isinstance(parent_ctx, dict):
        return "Subagent parent context is unavailable."
    try:
        definition = _load_agent_type(subagent_type)
    except ValueError as exc:
        return f"Subagent error: {exc}"

    depth = parent_ctx.get("depth", 0)
    if isinstance(depth, bool) or not isinstance(depth, int) or depth >= MAX_DEPTH:
        return "Subagent depth limit reached."

    from core import permissions, projects, tasks
    from .agent_tools import generate_json_schema_tools

    context = dict(parent_ctx)
    context["project_path"] = projects.get_active()
    context["web_enabled"] = permissions.is_web_enabled()
    context["chat_id"] = tasks.get_chat_id()
    context["_cancel_event"] = threading.Event()
    deadline = time.monotonic() + WALL_TIMEOUT_SECONDS
    context["_deadline"] = deadline
    context["depth"] = depth + 1

    result_queue = queue.Queue(maxsize=1)

    def worker():
        try:
            with _propagate_thread_context(context):
                with use_parent_context(context):
                    available = {
                        item["name"] for item in generate_json_schema_tools()
                    }
                    allowed = _allowed_tool_names(definition, available)
                    if context.get("provider") is not None:
                        result = _run_provider(
                            context, definition, allowed, prompt, deadline
                        )
                    else:
                        result = _run_ollama(
                            context, definition, allowed, prompt, deadline
                        )
        except Exception as exc:
            result = f"Subagent error: {exc}"
        result_queue.put(_truncate_result(str(result or "")))

    thread = threading.Thread(
        target=worker,
        name=f"horowa-subagent-{definition['name']}",
        daemon=True,
    )
    thread.start()
    while thread.is_alive():
        if time.monotonic() >= deadline:
            context["_cancel_event"].set()
            return "Subagent timed out after 60 seconds."
        if context["_cancel_event"].is_set():
            return "*(stopped)*"
        if _cancelled(context):
            context["_cancel_event"].set()
            return "*(stopped)*"
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            context["_cancel_event"].set()
            return "Subagent timed out after 60 seconds."
        thread.join(min(remaining, 0.1))
    if time.monotonic() >= deadline:
        context["_cancel_event"].set()
        return "Subagent timed out after 60 seconds."
    try:
        return result_queue.get_nowait()
    except queue.Empty:
        return "Subagent ended without a result."
