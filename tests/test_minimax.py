import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from garsyn.minimax import (
    MiniMaxError,
    build_video_content,
    download_file,
    generate_video,
    request_body,
    task_status,
    task_video_url,
    video_request_body,
    video_urls,
)


class RequestBodyTest(unittest.TestCase):
    def test_uses_responses_shape(self) -> None:
        self.assertEqual(
            request_body("  Hello  "),
            {"model": "MiniMax-H3-uncensored", "input": "Hello"},
        )

    def test_rejects_blank_prompt(self) -> None:
        with self.assertRaises(MiniMaxError):
            request_body("   ")


class VideoUrlTest(unittest.TestCase):
    def test_reads_video_tag(self) -> None:
        response = {
            "status": "completed",
            "output": [
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": '<video controls src="https://router.xiu.ai/v1/tasks/task_example/artifacts/video/content?access=token"></video>',
                        }
                    ],
                }
            ],
        }
        self.assertEqual(
            video_urls(response),
            [
                "https://router.xiu.ai/v1/tasks/task_example/artifacts/video/content?access=token"
            ],
        )

    def test_keeps_bare_url(self) -> None:
        response = {
            "output": [
                {"content": [{"text": "https://example.test/clip.mp4"}]}
            ]
        }
        self.assertEqual(video_urls(response), ["https://example.test/clip.mp4"])

    def test_dedupes(self) -> None:
        url = "https://example.test/clip.mp4"
        response = {
            "output": [
                {
                    "content": [
                        {"text": f'<video src="{url}"></video>'},
                        {"text": url},
                    ]
                }
            ]
        }
        self.assertEqual(video_urls(response), [url])


class VideoContentTest(unittest.TestCase):
    def test_builds_text_and_reference_images(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "ref.jpg"
            image.write_bytes(b"\xff\xd8\xfffakejpeg")
            content = build_video_content("hello", [image])
            self.assertEqual(content[0], {"type": "text", "text": "hello"})
            self.assertEqual(content[1]["type"], "image_url")
            self.assertEqual(content[1]["role"], "reference_image")
            url = content[1]["image_url"]["url"]
            self.assertTrue(url.startswith("data:image/jpeg;base64,"))
            encoded = url.split(",", 1)[1]
            self.assertEqual(base64.b64decode(encoded), b"\xff\xd8\xfffakejpeg")

    def test_video_request_body_defaults(self) -> None:
        body = video_request_body("shot")
        self.assertEqual(body["model"], "MiniMax-H3-uncensored")
        self.assertEqual(body["duration"], 5)
        self.assertEqual(body["resolution"], "768P")
        self.assertEqual(body["ratio"], "9:16")
        self.assertTrue(body["generate_audio"])
        self.assertEqual(body["content"][0]["text"], "shot")


class TaskParseTest(unittest.TestCase):
    def test_reads_nested_task(self) -> None:
        response = {
            "task": {
                "status": "succeeded",
                "content": {"url": "https://example.test/out.mp4"},
            }
        }
        self.assertEqual(task_status(response), "succeeded")
        self.assertEqual(task_video_url(response), "https://example.test/out.mp4")


class DownloadTest(unittest.TestCase):
    def test_writes_local_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "clip.mp4"

            class FakeResponse:
                def read(self) -> bytes:
                    return b"mp4-bytes"

                def __enter__(self) -> "FakeResponse":
                    return self

                def __exit__(self, *args: object) -> None:
                    return None

            with mock.patch(
                "garsyn.minimax.urllib.request.urlopen",
                return_value=FakeResponse(),
            ):
                path = download_file("https://example.test/out.mp4", dest)
            self.assertEqual(path.read_bytes(), b"mp4-bytes")


class GenerateVideoTest(unittest.TestCase):
    def test_create_poll_download(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.mp4"
            create = {"task_id": "task_123"}
            query = {
                "task": {
                    "id": "task_123",
                    "status": "succeeded",
                    "content": {"url": "https://example.test/out.mp4"},
                }
            }

            class FakeResponse:
                def __init__(self, payload: dict | bytes) -> None:
                    self.payload = payload

                def read(self) -> bytes:
                    if isinstance(self.payload, bytes):
                        return self.payload
                    return json.dumps(self.payload).encode()

                def __enter__(self) -> "FakeResponse":
                    return self

                def __exit__(self, *args: object) -> None:
                    return None

            def fake_urlopen(request, timeout=0):  # noqa: ANN001
                url = request.full_url
                if url.endswith("/v2/video_generation"):
                    return FakeResponse(create)
                if "/v2/query/video_generation/" in url:
                    return FakeResponse(query)
                if url.startswith("https://example.test/"):
                    return FakeResponse(b"video-bytes")
                raise AssertionError(url)

            with mock.patch.dict("os.environ", {"XIUAI_API_KEY": "sk-test"}):
                with mock.patch(
                    "garsyn.minimax.urllib.request.urlopen",
                    side_effect=fake_urlopen,
                ):
                    result = generate_video("prompt", output=out)
            self.assertEqual(result["task_id"], "task_123")
            self.assertEqual(result["status"], "succeeded")
            self.assertEqual(Path(result["output"]).read_bytes(), b"video-bytes")


if __name__ == "__main__":
    unittest.main()
