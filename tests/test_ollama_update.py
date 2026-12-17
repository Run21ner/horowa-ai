import asyncio
import os
import tempfile
import unittest
import zipfile
from unittest.mock import Mock, patch

from backend import api_settings, ollama_update, state
import ollama_proc


class OllamaUpdateTests(unittest.TestCase):
    def test_release_uses_semver_and_published_digest(self):
        digest = "a" * 64
        response = Mock()
        response.json.return_value = {
            "tag_name": "v0.10.2",
            "body": "Release notes",
            "assets": [{
                "name": "ollama-windows-amd64.zip",
                "browser_download_url": "https://github.com/ollama/ollama/releases/download/v0.10.2/ollama-windows-amd64.zip",
                "size": 1234,
                "digest": f"sha256:{digest}",
            }],
        }
        response.raise_for_status.return_value = None

        with patch.object(ollama_update.requests, "get", return_value=response) as get:
            release = ollama_update._fetch_latest_release()

        self.assertEqual(release["version"], "0.10.2")
        self.assertEqual(release["notes"], "Release notes")
        self.assertEqual(release["size"], 1234)
        self.assertEqual(release["sha256"], digest)
        self.assertEqual(get.call_args.kwargs["timeout"], 8)

    def test_prerelease_is_ignored(self):
        response = Mock()
        response.json.return_value = {
            "tag_name": "v0.11.0-rc1",
            "assets": [],
        }
        response.raise_for_status.return_value = None
        with patch.object(ollama_update.requests, "get", return_value=response):
            self.assertIsNone(ollama_update._fetch_latest_release())

    def test_status_compares_versions_and_caches_config(self):
        stored = {}
        release = {
            "version": "0.10.0",
            "notes": "Notes",
            "download_url": "https://github.com/ollama/ollama/releases/download/v0.10.0/ollama-windows-amd64.zip",
            "size": 10,
            "sha256": None,
        }
        with patch.object(ollama_update, "load_config", return_value={}), \
             patch.object(ollama_update, "save_config", side_effect=lambda cfg: stored.update(cfg)), \
             patch.object(ollama_update, "_cached_installed_version", return_value=("0.9.9", False)), \
             patch.object(ollama_update, "_fetch_latest_release", return_value=release), \
             patch.object(ollama_update.os.path, "isfile", return_value=True):
            result = ollama_update.get_update_status()

        self.assertTrue(result["update_available"])
        self.assertFalse(result["skipped"])
        self.assertFalse(result["install_available"])
        self.assertEqual(result["installed"], "0.9.9")
        self.assertEqual(result["latest"], "0.10.0")
        self.assertEqual(stored["ollama_installed_version"], "0.9.9")
        self.assertEqual(stored["ollama_latest_release"], release)
        self.assertIn("ollama_last_check", stored)

    def test_system_ollama_is_reported_as_externally_managed(self):
        with patch.object(ollama_update.os.path, "isfile", return_value=False), \
             patch.object(ollama_update.shutil, "which", return_value=r"C:\Ollama\ollama.exe"), \
             patch.object(ollama_update, "_version_from_executable", return_value="0.9.9"), \
             patch.object(ollama_update, "_version_from_server") as server_version:
            version, external = ollama_update.detect_installed_version()

        self.assertEqual(version, "0.9.9")
        self.assertTrue(external)
        server_version.assert_not_called()

    def test_busy_operations_refuse_update_and_new_operations(self):
        self.assertTrue(state.begin_engine_operation("model_pull"))
        try:
            accepted, error = state.begin_ollama_update()
            self.assertFalse(accepted)
            self.assertIn("model pull", error)
        finally:
            state.end_engine_operation("model_pull")

        accepted, error = state.begin_ollama_update()
        self.assertTrue(accepted, error)
        try:
            self.assertFalse(state.begin_engine_operation("chat_generation"))
        finally:
            state.end_ollama_update()

    def test_skip_and_snooze_preferences_are_persisted(self):
        stored = {}
        config = {
            "ollama_latest_release": {
                "version": "0.10.0",
            },
        }
        with patch.object(ollama_update, "load_config", return_value=config), \
             patch.object(ollama_update, "save_config", side_effect=lambda cfg: stored.update(cfg)):
            self.assertTrue(ollama_update.skip_version()["success"])
            snooze = ollama_update.snooze_update()

        self.assertEqual(stored["ollama_skipped_version"], "0.10.0")
        self.assertIn("ollama_update_snoozed_until", stored)
        self.assertTrue(snooze["success"])

    def test_ollama_process_start_is_idempotent_and_uses_configured_environment(self):
        process = Mock(poll=lambda: None)
        config = {
            "ollama_url": "http://127.0.0.1:11434",
            "ollama_models_dir": r"C:\models",
        }
        with patch.object(ollama_proc, "_proc", None), \
             patch.object(ollama_proc.os.path, "exists", return_value=True), \
             patch.object(ollama_proc, "load_config", return_value=config), \
             patch.object(ollama_proc.subprocess, "Popen", return_value=process) as popen:
            first = ollama_proc.start()
            second = ollama_proc.start()

        self.assertIs(first, process)
        self.assertIs(second, process)
        popen.assert_called_once()
        env = popen.call_args.kwargs["env"]
        self.assertEqual(env["OLLAMA_MODELS"], r"C:\models")
        self.assertEqual(env["OLLAMA_HOST"], "127.0.0.1:11434")

    def test_archive_rejects_protected_models_and_path_traversal(self):
        for member in ("data/models.bin", "../outside.txt"):
            with self.subTest(member=member), tempfile.TemporaryDirectory() as temp_dir:
                archive_path = os.path.join(temp_dir, "update.zip")
                stage_dir = os.path.join(temp_dir, "stage")
                os.mkdir(stage_dir)
                with zipfile.ZipFile(archive_path, "w") as archive:
                    archive.writestr("ollama.exe", b"exe")
                    archive.writestr(member, b"unsafe")
                with zipfile.ZipFile(archive_path) as archive:
                    with self.assertRaises(RuntimeError):
                        ollama_update._normalized_zip_entries(archive, stage_dir)
                self.assertFalse(os.path.exists(os.path.join(temp_dir, "outside.txt")))

    def test_archive_accepts_single_wrapper_folder(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            archive_path = os.path.join(temp_dir, "update.zip")
            stage_dir = os.path.join(temp_dir, "stage")
            os.mkdir(stage_dir)
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("release/ollama.exe", b"exe")
                archive.writestr("release/lib/runner.dll", b"runner")
            with zipfile.ZipFile(archive_path) as archive:
                entries = ollama_update._normalized_zip_entries(archive, stage_dir)

            self.assertEqual(set(entries), {"ollama.exe", "lib"})
            with open(os.path.join(stage_dir, "ollama.exe"), "rb") as installed:
                self.assertEqual(installed.read(), b"exe")

    def test_rollback_restores_runtime_without_touching_models_or_vosk(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            engine_dir = os.path.join(temp_dir, "horowa_engine")
            backup_dir = os.path.join(engine_dir, "_backup", "update-test")
            os.makedirs(os.path.join(engine_dir, "data"))
            os.makedirs(os.path.join(engine_dir, "vosk-model"))
            os.makedirs(os.path.join(engine_dir, "lib"))
            os.makedirs(backup_dir)
            with open(os.path.join(engine_dir, "data", "model.gguf"), "w") as f:
                f.write("models")
            with open(os.path.join(engine_dir, "vosk-model", "model.bin"), "w") as f:
                f.write("vosk")
            with open(os.path.join(engine_dir, "ollama.exe"), "w") as f:
                f.write("new exe")
            with open(os.path.join(engine_dir, "lib", "runner.dll"), "w") as f:
                f.write("new runtime")
            with open(os.path.join(backup_dir, "ollama.exe"), "w") as f:
                f.write("old exe")
            os.makedirs(os.path.join(backup_dir, "lib"))
            with open(os.path.join(backup_dir, "lib", "runner.dll"), "w") as f:
                f.write("old runtime")

            with patch.object(ollama_update, "ENGINE_DIR", engine_dir), \
                 patch.object(ollama_update.ollama_proc, "stop") as stop, \
                 patch.object(ollama_update.ollama_proc, "start", return_value=Mock(poll=lambda: None)):
                ollama_update._rollback(
                    backup_dir, ["ollama.exe", "lib"], ["ollama.exe", "lib"], True, None
                )

            stop.assert_called_once()
            with open(os.path.join(engine_dir, "ollama.exe")) as f:
                self.assertEqual(f.read(), "old exe")
            with open(os.path.join(engine_dir, "lib", "runner.dll")) as f:
                self.assertEqual(f.read(), "old runtime")
            self.assertTrue(os.path.isfile(os.path.join(engine_dir, "data", "model.gguf")))
            self.assertTrue(os.path.isfile(os.path.join(engine_dir, "vosk-model", "model.bin")))

    def test_failed_install_rolls_back_and_emits_error_state(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            engine_dir = os.path.join(temp_dir, "horowa_engine")
            backup_root = os.path.join(engine_dir, "_backup")
            archive_path = os.path.join(temp_dir, "download.zip")
            os.makedirs(os.path.join(engine_dir, "data"))
            os.makedirs(os.path.join(engine_dir, "vosk-model"))
            os.makedirs(os.path.join(engine_dir, "lib"))
            with open(os.path.join(engine_dir, "data", "model.gguf"), "w") as f:
                f.write("models")
            with open(os.path.join(engine_dir, "vosk-model", "model.bin"), "w") as f:
                f.write("vosk")
            with open(os.path.join(engine_dir, "ollama.exe"), "w") as f:
                f.write("old exe")
            with open(os.path.join(engine_dir, "lib", "runner.dll"), "w") as f:
                f.write("old runtime")
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("ollama.exe", b"new exe")
                archive.writestr("lib/runner.dll", b"new runtime")

            process = Mock(poll=lambda: None)
            release = {
                "version": "0.10.0",
                "download_url": "https://github.com/ollama/ollama/releases/download/v0.10.0/ollama-windows-amd64.zip",
            }
            with patch.object(ollama_update, "ENGINE_DIR", engine_dir), \
                 patch.object(ollama_update, "OLLAMA_BACKUP_DIR", backup_root), \
                 patch.object(ollama_update, "_download_release", return_value=archive_path), \
                 patch.object(ollama_update, "_wait_for_version", side_effect=RuntimeError("version mismatch")), \
                 patch.object(ollama_update.ollama_proc, "stop") as stop, \
                 patch.object(ollama_update.ollama_proc, "start", return_value=process), \
                 patch.object(ollama_update, "_emit_state") as emit_state, \
                 patch.object(ollama_update, "_emit"):
                ollama_update._install_worker(release, "0.9.9")

            self.assertEqual(stop.call_count, 2)
            with open(os.path.join(engine_dir, "ollama.exe")) as f:
                self.assertEqual(f.read(), "old exe")
            with open(os.path.join(engine_dir, "lib", "runner.dll")) as f:
                self.assertEqual(f.read(), "old runtime")
            self.assertTrue(os.path.isfile(os.path.join(engine_dir, "data", "model.gguf")))
            self.assertTrue(os.path.isfile(os.path.join(engine_dir, "vosk-model", "model.bin")))
            self.assertEqual(emit_state.call_args.args[0], "error")
            self.assertFalse(os.path.exists(backup_root))

    def test_update_endpoint_returns_status_payload(self):
        expected = {
            "installed": "0.9.0",
            "latest": "0.10.0",
            "update_available": True,
            "notes": "",
            "download_url": None,
            "skipped": False,
        }
        with patch("backend.ollama_update.get_update_status", return_value=expected):
            actual = asyncio.run(api_settings.ollama_update_status())
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
