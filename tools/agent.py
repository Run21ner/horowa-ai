from core import subagents

SKILL_NAME = "agent"
SKILL_DESCRIPTION = "Delegate a focused task to a bounded Explore or general-purpose subagent."
SKILL_KEYWORDS = ["subagent", "delegate", "agent"]
SKILL_READ_ONLY = True
SKILL_APPROVAL_REQUIRED = False
SKILL_PARAMETERS = {
    "subagent_type": {
        "type": "string",
        "description": "Subagent type: Explore or general-purpose",
    },
    "prompt": {"type": "string", "description": "Detailed task for the subagent"},
    "description": {"type": "string", "description": "Short objective shown to the subagent"},
}
SKILL_REQUIRED_PARAMS = ["subagent_type", "prompt", "description"]


def execute(args, approval_callback=None, minimize_callback=None):
    args = args or {}
    subagent_type = args.get("subagent_type")
    prompt = args.get("prompt")
    description = args.get("description")
    if not isinstance(prompt, str) or not prompt.strip():
        return {"success": False, "message": "A non-empty subagent prompt is required."}
    if not isinstance(description, str) or not description.strip():
        return {"success": False, "message": "A non-empty subagent description is required."}

    parent_ctx = subagents.get_parent_context()
    if parent_ctx is None:
        return {"success": False, "message": "Subagents can only run inside an active chat."}
    task_prompt = f"Objective: {description.strip()}\n\n{prompt.strip()}"
    return {
        "success": True,
        "message": subagents.run_subagent(subagent_type, task_prompt, parent_ctx),
    }
