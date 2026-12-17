import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from backend import ws_handlers
from core import permissions, projects, subagents, tasks


class FakeProvider:
    def __init__(self):
        self._history = ["parent history"]
        self.calls = []

    def chat(self, prompt, **kwargs):
        from core.subagents import get_parent_context

        self.calls.append({
            "prompt": prompt,
            "allowed": set(self.allowed_tools),
            "history": list(self._history),
            "project": projects.get_active(),
            "web": permissions.is_web_enabled(),
            "chat_id": tasks.get_chat_id(),
            "sid": getattr(ws_handlers._confirm_context, "sid", None),
            "depth": get_parent_context()["depth"],
        })
        callback = kwargs["tool_callback"]
        callback({"phase": "start", "name": "grep"})
        return "subagent answer"


class SubagentTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        projects.set_active(self.temp_dir.name)
        permissions.set_web_enabled(True)
        tasks.set_chat_id("chat-subagent")
        ws_handlers._confirm_context.sid = "sid-subagent"
        self.schemas = patch(
            "core.agent_tools.generate_json_schema_tools",
            return_value=[
                {"name": name}
                for name in (
                    "grep", "project_read", "project_list", "read_file",
                    "web_search", "read_webpage", "powershell", "agent",
                    "task_create",
                )
            ],
        )
        self.schemas.start()

    def tearDown(self):
        self.schemas.stop()
        projects.set_active(None)
        permissions.set_web_enabled(False)
        tasks.set_chat_id(None)
        ws_handlers._confirm_context.sid = None
        self.temp_dir.cleanup()

    def _context(self, provider=None):
        return {
            "provider": provider,
            "sid": "sid-subagent",
            "cancel_check": lambda _sid: False,
            "tool_callback": Mock(),
            "confirm_callback": Mock(return_value=True),
            "minimize_callback": Mock(),
        }

    def test_explore_filters_tools_and_propagates_chat_context(self):
        provider = FakeProvider()
        events = []
        context = self._context(provider)
        context["tool_callback"] = events.append

        result = subagents.run_subagent(
            "Explore", "Inspect the project", context
        )

        self.assertEqual(result, "subagent answer")
        seen = provider.calls[0]
        self.assertEqual(
            seen["allowed"],
            {"grep", "project_read", "project_list", "read_file",
             "web_search", "read_webpage"},
        )
        self.assertEqual(seen["history"], [])
        self.assertEqual(seen["project"], self.temp_dir.name)
        self.assertTrue(seen["web"])
        self.assertEqual(seen["chat_id"], "chat-subagent")
        self.assertEqual(seen["sid"], "sid-subagent")
        self.assertEqual(seen["depth"], 1)
        self.assertEqual(events[0]["subagent_name"], "Explore")
        self.assertTrue(events[0]["subagent"])
        self.assertEqual(provider._history, ["parent history"])

    def test_general_purpose_excludes_agent_and_approval_is_labeled(self):
        provider = FakeProvider()
        context = self._context(provider)

        result = subagents.run_subagent(
            "general-purpose", "Inspect this task", context
        )

        self.assertEqual(result, "subagent answer")
        self.assertNotIn("agent", provider.calls[0]["allowed"])
        confirm = subagents._confirm_callback(context, "Explore")
        self.assertTrue(confirm("Remove-Item file", "A destructive command"))
        context["confirm_callback"].assert_called_once_with(
            "Remove-Item file", "From subagent Explore: A destructive command"
        )

    def test_depth_and_wall_time_limits(self):
        self.assertIn(
            "depth limit",
            subagents.run_subagent(
                "Explore", "nested", {"depth": 1}
            ).lower(),
        )
        provider = Mock()
        provider.chat.side_effect = lambda *_args, **_kwargs: time.sleep(0.1)
        with patch.object(subagents, "WALL_TIMEOUT_SECONDS", 0.02):
            result = subagents.run_subagent(
                "Explore", "wait", self._context(provider)
            )
        self.assertIn("timed out", result.lower())
        time.sleep(0.12)

    def test_ollama_without_tools_uses_a_single_shot(self):
        response = Mock(status_code=200)
        response.json.return_value = {"message": {"content": "offline answer"}}
        context = self._context()
        context["ollama"] = {
            "model": "local-model",
            "url": "http://localhost:11434",
            "system_prompt": "system",
            "tools_enabled": False,
        }
        with patch.object(subagents, "_ollama_request", return_value=response) as request:
            result = subagents.run_subagent("Explore", "offline task", context)

        self.assertEqual(result, "offline answer")
        self.assertIsNone(request.call_args.args[2])
        self.assertEqual(request.call_args.args[1][-1]["content"], "offline task")

    def test_result_limit_and_subagent_task_ownership(self):
        result = subagents._truncate_result("x" * 9000)
        self.assertLessEqual(len(result), 8000)
        self.assertIn("output truncated", result)

        with patch("core.agent_tools.execute_tool", return_value="created") as execute:
            executor = subagents._subagent_tool_executor(
                self._context(), "general-purpose", Mock(), None
            )
            self.assertEqual(
                executor("task_create", {"subject": "Delegated task"}),
                "created",
            )
        self.assertEqual(
            execute.call_args.args[1]["owner"],
            "subagent general-purpose",
        )


if __name__ == "__main__":
    unittest.main()
