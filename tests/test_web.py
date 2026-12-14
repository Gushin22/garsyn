import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from garsyn import config, web


class WebAppTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        web.JOBS_ROOT = Path(self.tmp.name) / "jobs"
        config.CONFIG_DIR = Path(self.tmp.name) / "cfg"
        config.CONFIG_ENV = config.CONFIG_DIR / "config.env"
        web._jobs.clear()
        os.environ.pop("XIUAI_API_KEY", None)
        self.client = web.app.test_client()

    def test_index_renders(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"garsyn", response.data)

    def test_save_key(self) -> None:
        response = self.client.post(
            "/api/settings/key",
            json={"api_key": "sk-local-test"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["key_ready"])
        self.assertEqual(os.environ.get("XIUAI_API_KEY"), "sk-local-test")
        self.assertTrue(config.CONFIG_ENV.is_file())

    def test_create_job_requires_key(self) -> None:
        response = self.client.post(
            "/api/jobs",
            data={"prompt": "hello", "duration": "5"},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("API", response.get_json()["error"])

    def test_create_job_starts_worker(self) -> None:
        started = []

        def fake_thread(*, target, args, daemon):  # noqa: ANN001
            started.append((target, args, daemon))

            class Dummy:
                def start(self) -> None:
                    return None

            return Dummy()

        self.client.post("/api/settings/key", json={"api_key": "sk-test"})
        with mock.patch("garsyn.web.threading.Thread", side_effect=fake_thread):
            response = self.client.post(
                "/api/jobs",
                data={
                    "prompt": "hello clip",
                    "duration": "5",
                    "resolution": "768P",
                    "ratio": "9:16",
                    "images": (io.BytesIO(b"\xff\xd8\xffimg"), "ref.jpg"),
                },
                content_type="multipart/form-data",
            )
        self.assertEqual(response.status_code, 201)
        payload = response.get_json()
        self.assertEqual(payload["status"], "queued")
        self.assertEqual(payload["image_count"], 1)
        self.assertEqual(len(started), 1)

        listed = self.client.get("/api/jobs").get_json()
        self.assertEqual(len(listed["jobs"]), 1)

    def test_background_server_ready(self) -> None:
        url, port = web.start_background_server(host="127.0.0.1", port=None)
        self.assertTrue(url.startswith("http://127.0.0.1:"))
        self.assertGreater(port, 0)
        health = self.client.get("/api/health")
        # Direct client still works; also hit the live server.
        import urllib.request

        with urllib.request.urlopen(f"{url}/api/health", timeout=3) as response:
            self.assertEqual(response.status, 200)


if __name__ == "__main__":
    unittest.main()
