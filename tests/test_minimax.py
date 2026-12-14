import unittest

from garsyn.minimax import MiniMaxError, request_body, video_urls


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


if __name__ == "__main__":
    unittest.main()
