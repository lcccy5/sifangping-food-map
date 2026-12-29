"""模拟 Ollama 返回值；测试无需联网或模型文件。"""

import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from src import models


class ModelTests(unittest.TestCase):
    @patch.object(models, "BATCH_SIZE", 2)
    @patch.object(models, "_post")
    def test_batches_normalized_in_order(self, post):
        self.assertEqual(models.embed([]), [])
        post.assert_not_called()
        post.side_effect = [{"embeddings": [[3, 4], [0, -5]]}, {"embeddings": [[2, 0]]}]
        self.assertEqual(models.embed(["甜", "酸", "香"]), [[.6, .8], [0, -1], [1, 0]])
        self.assertEqual([c.args[1]["input"] for c in post.call_args_list], [["甜", "酸"], ["香"]])
        self.assertFalse(post.call_args.args[1]["truncate"])

    @patch.object(models, "_post")
    def test_invalid_vectors(self, post):
        for rows in ([], [[]], [[0]], [[float("nan")]], [[float("inf")]], [[True]], [["1"]]):
            with self.subTest(rows=rows), self.assertRaises(RuntimeError):
                post.return_value = {"embeddings": rows}
                models.embed(["鲜"])
        with patch.object(models, "BATCH_SIZE", 1), self.assertRaises(RuntimeError):
            post.side_effect = [{"embeddings": [[1, 2]]}, {"embeddings": [[1]]}]
            models.embed(["鲜", "甜"])

    @patch.object(models, "_post")
    def test_bad_input_rejected_before_request(self, post):
        with self.assertRaises(ValueError):
            models.embed([" "])
        with self.assertRaises(ValueError):
            models.chat("")
        with self.assertRaises(ValueError):
            models.chat("说明", image=b"")
        post.assert_not_called()

    @patch.object(models._client, "open")
    def test_image_schema_and_request(self, opener):
        opener.return_value = io.BytesIO(b'{"message":{"content":"{}"},"done":true}')
        schema = {"type": "object"}
        self.assertEqual(models.chat("看图", b"abc", schema), "{}")
        request = opener.call_args.args[0]
        raw = models.CHAT_MODEL == "qwen3-vl:2b"
        self.assertEqual(request.full_url, models.BASE_URL + ("/api/generate" if raw else "/api/chat"))
        self.assertEqual(opener.call_args.kwargs["timeout"], models.TIMEOUT)
        payload = json.loads(request.data)
        self.assertEqual((payload if raw else payload["messages"][0])["images"], ["YWJj"])
        self.assertEqual(payload["format"], schema)
        self.assertFalse(payload["think"])
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["options"]["temperature"], 0)

    @patch.object(models, "_post")
    def test_text_only_and_invalid_response(self, post):
        post.return_value = {"message": {"content": "  鲜美  "}}
        self.assertEqual(models.chat("味道"), "鲜美")
        self.assertNotIn("images", post.call_args.args[1]["messages"][0])
        self.assertNotIn("format", post.call_args.args[1])
        with self.assertRaises(RuntimeError):
            models.chat("味道", schema={"type": "object"})
        for data in ({}, {"message": {"content": " "}}, {"done_reason": "length", "message": {"content": "片段"}}):
            with self.subTest(data=data), self.assertRaises(RuntimeError):
                post.return_value = data
                models.chat("味道")

    @patch.object(models._client, "open")
    def test_service_errors(self, opener):
        missing = HTTPError("localhost", 404, "missing", {}, io.BytesIO(b"missing"))
        for error, message in [(missing, "ollama pull"), (TimeoutError(), "超时"),
                               (URLError(TimeoutError()), "超时"), (URLError("offline"), "启动")]:
            with self.subTest(error=error), self.assertRaisesRegex(RuntimeError, message):
                opener.side_effect = error
                models.chat("辣")
        opener.side_effect = None
        opener.return_value = io.BytesIO(b"not json")
        with self.assertRaisesRegex(RuntimeError, "JSON"):
            models.chat("辣")


if __name__ == "__main__":
    unittest.main()
