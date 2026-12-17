import json

from core import tasks

SKILL_NAME = "task_tools"
SKILL_DESCRIPTION = "Manage the current chat's task checklist."
SKILL_KEYWORDS = ["task", "tasks", "checklist", "todo"]
SKILL_READ_ONLY = True
SKILL_APPROVAL_REQUIRED = False
SKILL_TOOLS = {
    "task_create": {
        "description": "Create a pending task in the current chat.",
        "parameters": {
            "subject": {"type": "string", "description": "Short task title"},
            "description": {"type": "string", "description": "Task details"},
            "owner": {"type": "string", "description": "Task owner (defaults to assistant)"},
        },
        "required": ["subject"],
    },
    "task_update": {
        "description": "Update a task's status, subject, or blocking dependencies.",
        "parameters": {
            "task_id": {"type": "string", "description": "Task ID to update"},
            "status": {
                "type": "string",
                "description": "pending, in_progress, completed, or deleted",
            },
            "subject": {"type": "string", "description": "Replacement task title"},
            "dependencies": {
                "type": "array",
                "description": "Task IDs that must be completed before this task",
                "items": {"type": "string", "description": "Blocking task ID"},
            },
        },
        "required": ["task_id"],
    },
    "task_list": {
        "description": "List tasks in the current chat.",
        "parameters": {
            "status": {"type": "string", "description": "Optional task status filter"},
            "owner": {"type": "string", "description": "Optional task owner filter"},
            "include_deleted": {
                "type": "boolean",
                "description": "Include deleted tasks",
            },
        },
        "required": [],
    },
    "task_get": {
        "description": "Get a task by ID from the current chat.",
        "parameters": {
            "task_id": {"type": "string", "description": "Task ID to retrieve"},
        },
        "required": ["task_id"],
    },
}


def _result(value):
    return {
        "success": True,
        "message": json.dumps(value, ensure_ascii=False),
        "data": value,
    }


def _chat_id():
    chat_id = tasks.get_chat_id()
    if not chat_id:
        raise ValueError("No active chat is available for task tools.")
    return chat_id


def _notify(chat_id):
    from backend.ws_handlers import emit_tasks_updated

    emit_tasks_updated(chat_id)


def execute_tool(name, args, approval_callback=None, minimize_callback=None):
    args = args or {}
    try:
        chat_id = _chat_id()
        if name == "task_create":
            task = tasks.create_task(
                chat_id,
                args.get("subject"),
                args.get("description", ""),
                args.get("owner", "assistant"),
            )
            _notify(chat_id)
            return _result(task)
        if name == "task_update":
            task = tasks.update_task(
                chat_id,
                args.get("task_id"),
                status=args.get("status"),
                subject=args.get("subject"),
                dependencies=args.get("dependencies"),
            )
            _notify(chat_id)
            return _result(task)
        if name == "task_list":
            return _result(tasks.list_tasks(
                chat_id,
                status=args.get("status"),
                owner=args.get("owner"),
                include_deleted=args.get("include_deleted", False),
            ))
        if name == "task_get":
            task = tasks.get_task(chat_id, args.get("task_id"))
            if task is None:
                return {"success": False, "message": "Task not found."}
            return _result(task)
        return {"success": False, "message": f"Unknown task tool: {name}"}
    except ValueError as exc:
        return {"success": False, "message": str(exc)}


def execute(args, approval_callback=None, minimize_callback=None):
    return {
        "success": False,
        "message": "Call one of the task-specific tools instead.",
    }
