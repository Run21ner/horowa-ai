import asyncio
import unittest
from unittest.mock import patch

from backend import api_downloads, api_settings


class FakeJob:
    RUNNING = "running"
    PAUSED = "paused"

    def __init__(self, key, label, url, dest_dir, on_progress, on_state,
                 extract_zip=True, final_name=None):
        self.key = key
        self.label = label
        self.state = self.RUNNING
        self.actions = []

    def pause(self):
        self.state = self.PAUSED
        self.actions.append("pause")

    def resume(self):
        self.state = self.RUNNING
        self.actions.append("resume")

    def cancel(self):
        self.actions.append("cancel")


class DownloadControlTests(unittest.TestCase):
    def setUp(self):
        self.jobs = api_downloads._jobs
        api_downloads._jobs = {}

    def tearDown(self):
        api_downloads._jobs = self.jobs

    def test_registered_download_can_be_paused_resumed_and_cancelled(self):
        with patch.object(api_downloads, "_DownloadJob", FakeJob):
            result = api_downloads.start_download(
                "ollama_engine", "Ollama engine", "https://example.test/ollama.zip", "."
            )

        self.assertTrue(result["success"])
        job = api_downloads._jobs["ollama_engine"]
        asyncio.run(api_downloads.pause_download("ollama_engine"))
        asyncio.run(api_downloads.resume_download("ollama_engine"))
        asyncio.run(api_downloads.cancel_download("ollama_engine"))

        self.assertEqual(job.actions, ["pause", "resume", "cancel"])
        self.assertNotIn("ollama_engine", api_downloads._jobs)

    def test_ollama_settings_download_uses_controlled_job_manager(self):
        with patch.object(api_settings, "ENGINE_PATH", r"C:\missing\ollama.exe"), \
             patch.object(api_downloads, "start_download", return_value={"success": True}) as start:
            result = asyncio.run(api_settings.ollama_download())

        self.assertTrue(result["success"])
        self.assertEqual(start.call_args.args[:3], (
            "ollama_engine", "Ollama engine", api_settings.OLLAMA_DOWNLOAD_URL
        ))

    def test_progress_event_includes_values_used_by_download_card(self):
        with patch.object(api_downloads, "_emit") as emit:
            api_downloads._on_progress("ollama_engine", 100, 500, 20, 10)

        event, payload = emit.call_args.args
        self.assertEqual(event, "download_progress")
        self.assertEqual(
            (payload["downloaded"], payload["total"], payload["speed"], payload["eta"], payload["pct"]),
            (100, 500, 20, 10, 20),
        )

    def test_animation_settings_get_defaults_unsaved_values_for_client(self):
        with patch.object(api_settings, "load_config", return_value={}), \
             patch.object(api_settings.os.path, "isdir", return_value=False), \
             patch.object(api_settings.os.path, "exists", return_value=False):
            settings = asyncio.run(api_settings.get_settings())

        animations = settings["animations"]
        self.assertIsNone(animations["anim_global"])
        self.assertIsNone(animations["anim_panels"])
        self.assertEqual(animations["anim_speed"], "normal")

    def test_animation_settings_save_only_accepts_known_values(self):
        saved = {}
        request = api_settings.SettingsRequest(animations={
            "anim_global": False,
            "anim_panels": True,
            "anim_speed": "fast",
            "anim_chat": "off",
            "unknown": True,
        })
        with patch.object(api_settings, "load_config", return_value={}), \
             patch.object(api_settings, "save_config", side_effect=lambda cfg: saved.update(cfg)), \
             patch.object(api_settings.state, "peek_core", return_value=None):
            result = asyncio.run(api_settings.save_settings(request))

        self.assertTrue(result["success"])
        self.assertEqual(saved, {
            "anim_global": False,
            "anim_panels": True,
            "anim_speed": "fast",
        })


if __name__ == "__main__":
    unittest.main()
