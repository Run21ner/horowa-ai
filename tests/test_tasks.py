import json
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

from backend import ws_handlers
from core import skills_handler, tasks
from tools import task_tools


class TaskStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage_patcher = patch.object(tasks, "TASKS_DIR", self.temp_dir.name)
        self.storage_patcher.start()

    def tearDown(self):
        tasks.set_chat_id(None)
        self.storage_patcher.stop()
        self.temp_dir.cleanup()

    def test_owner_has_one_in_progress_task_and_blockers_gate_completion(self):
        blocker = tasks.create_task("chat-a", "Prepare schema", owner="alice")
        dependent = tasks.create_task("chat-a", "Add endpoint", owner="alice")
        tasks.update_task("chat-a", blocker["id"], status="in_progress")
        with self.assertRaisesRegex(ValueError, "already has an in-progress"):
            tasks.update_task("chat-a", dependent["id"], status="in_progress")

        tasks.update_task("chat-a", dependent["id"], dependencies=[blocker["id"]])
        with self.assertRaisesRegex(ValueError, "blockers are open"):
            tasks.update_task("chat-a", dependent["id"], status="completed")

        tasks.update_task("chat-a", blocker["id"], status="completed")
        completed = tasks.update_task("chat-a", dependent["id"], status="completed")
        self.assertEqual(completed["status"], "completed")

    def test_rejects_dependency_cycles_and_keeps_chat_storage_separate(self):
        first = tasks.create_task("chat-a", "First")
        second = tasks.create_task("chat-a", "Second")
        tasks.update_task("chat-a", second["id"], dependencies=[first["id"]])
        with self.assertRaisesRegex(ValueError, "cycle"):
            tasks.update_task("chat-a", first["id"], dependencies=[second["id"]])

        tasks.create_task("chat-b", "Other chat task")
        self.assertEqual(len(tasks.list_tasks("chat-a")), 2)
        self.assertEqual(len(tasks.list_tasks("chat-b")), 1)

    def test_concurrent_creates_are_preserved_with_atomic_storage(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(
                lambda index: tasks.create_task("chat-concurrent", f"Task {index}"),
                range(20),
            ))
        records = tasks.list_tasks("chat-concurrent")
        self.assertEqual(len(records), 20)
        path = os.path.join(self.temp_dir.name, "chat-concurrent.json")
        with open(path, encoding="utf-8") as source:
            self.assertEqual(len(json.load(source)), 20)

    def test_chat_id_context_is_thread_local(self):
        tasks.set_chat_id("chat-a")
        values = []
        worker = threading.Thread(target=lambda: values.append(tasks.get_chat_id()))
        worker.start()
        worker.join()
        self.assertEqual(tasks.get_chat_id(), "chat-a")
        self.assertEqual(values, [None])


class TaskToolTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage_patcher = patch.object(tasks, "TASKS_DIR", self.temp_dir.name)
        self.storage_patcher.start()
        tasks.set_chat_id("chat-tools")
        self.discovered_patcher = patch.object(
            skills_handler,
            "_discovered",
            [("task_tools.py", task_tools, None)],
        )
        self.disabled_patcher = patch.object(skills_handler, "_disabled_skills", set())
        self.hidden_patcher = patch.object(skills_handler, "_hidden", return_value=False)
        self.discovered_patcher.start()
        self.disabled_patcher.start()
        self.hidden_patcher.start()

    def tearDown(self):
        tasks.set_chat_id(None)
        self.hidden_patcher.stop()
        self.disabled_patcher.stop()
        self.discovered_patcher.stop()
        self.storage_patcher.stop()
        self.temp_dir.cleanup()

    def test_four_tools_are_registered_and_dependencies_are_array_schema(self):
        tools = skills_handler.generate_json_schema_tools()
        self.assertEqual(
            {tool["name"] for tool in tools},
            {"task_create", "task_update", "task_list", "task_get"},
        )
        dependencies = next(
            tool for tool in tools if tool["name"] == "task_update"
        )["parameters"]["properties"]["dependencies"]
        self.assertEqual(dependencies["type"], "array")
        self.assertEqual(dependencies["items"]["type"], "string")

        gemini_tools = skills_handler.generate_gemini_tools()
        declarations = [
            declaration
            for tool in gemini_tools
            for declaration in tool.function_declarations
        ]
        self.assertEqual(
            {declaration.name for declaration in declarations},
            {"task_create", "task_update", "task_list", "task_get"},
        )

    def test_named_tool_dispatches_without_approval(self):
        confirmation = Mock()
        with patch.object(task_tools, "_notify"):
            result = skills_handler.execute_skill(
                "task_create",
                {"subject": "Create tests"},
                confirm_callback=confirmation,
            )
        confirmation.assert_not_called()
        self.assertIn("Create tests", result)
        self.assertEqual(len(tasks.list_tasks("chat-tools")), 1)

    def test_task_updates_are_emitted_only_to_matching_chat_sessions(self):
        tasks.create_task("chat-tools", "Emit task update")
        active_chats = {"sid-current": "chat-tools", "sid-other": "other-chat"}
        with patch.object(ws_handlers, "_active_chat", active_chats), \
             patch.object(ws_handlers, "_emit") as emit:
            ws_handlers.emit_tasks_updated("chat-tools")

        emit.assert_called_once()
        self.assertEqual(emit.call_args.args[0], "tasks_updated")
        self.assertEqual(emit.call_args.kwargs["to"], "sid-current")
        self.assertEqual(emit.call_args.args[1]["tasks"][0]["subject"], "Emit task update")

    def test_websocket_chat_sets_and_clears_task_chat_context(self):
        observed = []
        with patch.object(ws_handlers.state, "begin_engine_operation", return_value=True), \
             patch.object(ws_handlers.state, "end_engine_operation"), \
             patch.object(
                 ws_handlers,
                 "_run_chat_active",
                 side_effect=lambda *_args: observed.append(tasks.get_chat_id()),
             ):
            ws_handlers._run_chat("sid", None, "message", "chat-scope")

        self.assertEqual(observed, ["chat-scope"])
        self.assertIsNone(tasks.get_chat_id())


if __name__ == "__main__":
    unittest.main()
