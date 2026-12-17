import os
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core import permissions, projects
from tools import powershell


class PowerShellToolTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        projects.set_active(self.temp_dir.name)
        os.makedirs(os.path.join(self.temp_dir.name, "subdir"))

    def tearDown(self):
        projects.set_active(None)
        self.temp_dir.cleanup()

    def test_runs_powershell_with_captured_output_and_exit_code(self):
        process = Mock()
        process.communicate.return_value = (b"output", b"warning")
        process.returncode = 4
        command = "Get-Content file.txt"
        with patch.object(powershell, "_is_windows", return_value=True), \
             patch.object(powershell.subprocess, "Popen", return_value=process) as popen:
            result = powershell.execute({
                "command": command,
                "working_dir": "subdir",
                "timeout": 12,
            })

        self.assertFalse(result["success"])
        self.assertEqual(result["data"]["returncode"], 4)
        self.assertEqual(result["message"], "output\n[stderr]\nwarning")
        argv = popen.call_args.args[0]
        self.assertEqual(argv, [
            "powershell.exe", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "Bypass", "-Command", command,
        ])
        self.assertEqual(popen.call_args.kwargs["cwd"], os.path.join(self.temp_dir.name, "subdir"))

    def test_rejects_working_directory_escape_and_excessive_timeout(self):
        with patch.object(powershell, "_is_windows", return_value=True):
            outside = powershell.execute({"command": "Get-Process", "working_dir": ".."})
            timeout = powershell.execute({"command": "Get-Process", "timeout": 121})
        self.assertIn("inside the active project", outside["message"])
        self.assertIn("1 to 120", timeout["message"])

    def test_refuses_to_run_off_windows(self):
        with patch.object(powershell, "_is_windows", return_value=False), \
             patch.object(powershell.subprocess, "Popen") as popen:
            result = powershell.execute({"command": "Get-Process"})
        self.assertIn("only on Windows", result["message"])
        popen.assert_not_called()

    def test_truncates_combined_output(self):
        process = Mock()
        process.communicate.return_value = (b"x" * 9000, b"")
        process.returncode = 0
        with patch.object(powershell, "_is_windows", return_value=True), \
             patch.object(powershell.subprocess, "Popen", return_value=process):
            result = powershell.execute({"command": "Get-Process"})
        self.assertLessEqual(len(result["message"]), 8000)
        self.assertIn("output truncated", result["message"])

    def test_timeout_attempts_to_kill_the_process_tree(self):
        process = Mock()
        process.pid = 1234
        process.poll.return_value = None
        process.communicate.side_effect = [
            subprocess.TimeoutExpired("powershell.exe", 1),
            (b"", b""),
        ]
        with patch.object(powershell, "_is_windows", return_value=True), \
             patch.object(powershell.subprocess, "Popen", return_value=process), \
             patch.object(powershell.subprocess, "run", return_value=Mock(returncode=0)) as run:
            result = powershell.execute({"command": "Get-Process", "timeout": 1})

        self.assertFalse(result["success"])
        self.assertIn("timed out", result["message"])
        self.assertEqual(run.call_args.args[0], ["taskkill", "/PID", "1234", "/T", "/F"])


class PowerShellPermissionTests(unittest.TestCase):
    def setUp(self):
        self.skill = SimpleNamespace(
            SKILL_NAME="powershell",
            SKILL_APPROVAL_REQUIRED=True,
        )
        self.mode_patcher = patch.object(permissions, "get_mode", return_value=permissions.AUTO)
        self.mode_patcher.start()

    def tearDown(self):
        self.mode_patcher.stop()

    def test_read_only_fast_path_skips_approval(self):
        for command in (
            "Get-ChildItem -Force",
            "Get-Content file.txt | Select-String pattern",
            "Get-Process",
            "Get-Service",
        ):
            with self.subTest(command=command):
                self.assertFalse(permissions.needs_confirmation(
                    self.skill, {"command": command}
                ))

    def test_mutating_or_dynamic_commands_require_approval(self):
        for command in (
            "Get-Content file.txt; Get-Process",
            "Get-Content file.txt | Invoke-Expression",
            "Get-Content file.txt | iex",
            "Remove-Item file.txt",
            "Set-Content file.txt value",
            "Start-Process notepad",
            "powershell.exe -EncodedCommand abc",
            "Invoke-WebRequest https://example.invalid/file",
        ):
            with self.subTest(command=command):
                self.assertTrue(permissions.needs_confirmation(
                    self.skill, {"command": command}
                ))


if __name__ == "__main__":
    unittest.main()
