"""Offline tests for swarm_sprint.backends (no network)."""

import json
import unittest
import urllib.error
from unittest import mock

from swarm_sprint import backends
from swarm_sprint.backends import (BackendError, BackendUnavailable,
                                   DirectAPIBackend, OpenClawBackend,
                                   RateLimitError, StubBackend,
                                   with_retries)


def http_error(code, body=b"{}"):
    # fp=None: no real file to leak/close in tests; production guards on e.fp.
    return urllib.error.HTTPError("https://x.test", code, "err", {}, None)


class TestWithRetries(unittest.TestCase):
    def test_succeeds_after_transient_failures(self):
        calls = {"n": 0}

        def fn():
            calls["n"] += 1
            if calls["n"] < 3:
                raise RateLimitError("429")
            return "ok"

        self.assertEqual(with_retries(fn, attempts=5, base_delay_s=0), "ok")
        self.assertEqual(calls["n"], 3)

    def test_gives_up_after_attempts(self):
        def fn():
            raise RateLimitError("429")

        with self.assertRaises(RateLimitError):
            with_retries(fn, attempts=3, base_delay_s=0)

    def test_permanent_error_not_retried(self):
        calls = {"n": 0}

        def fn():
            calls["n"] += 1
            raise BackendError("bad request")

        with self.assertRaises(BackendError):
            with_retries(fn, attempts=5, base_delay_s=0)
        self.assertEqual(calls["n"], 1)


class TestDirectAPIBackend(unittest.TestCase):
    def _cfg(self, key="sk-test"):
        cfg = mock.Mock()
        cfg.model = "gpt-oss-120b"
        cfg.base_url = "https://api.cerebras.ai/v1"
        cfg.api_key = key
        cfg.request_timeout_s = 5
        cfg.max_retries = 4
        return cfg

    def test_unavailable_without_key(self):
        b = DirectAPIBackend(self._cfg(key=None))
        self.assertFalse(b.available())
        with self.assertRaises(BackendUnavailable):
            b.complete("hi")

    def test_parses_openai_response(self):
        body = json.dumps({
            "choices": [{"message": {"content": "answer text"}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7},
        }).encode()
        resp = mock.Mock()
        resp.read.return_value = body
        resp.__enter__ = lambda s: s
        resp.__exit__ = lambda *a: False
        b = DirectAPIBackend(self._cfg())
        with mock.patch("urllib.request.urlopen", return_value=resp):
            out = b.complete("hi")
        self.assertEqual(out["text"], "answer text")
        self.assertEqual(out["prompt_tokens"], 11)
        self.assertEqual(out["completion_tokens"], 7)
        self.assertGreaterEqual(out["elapsed_s"], 0)

    def test_429_then_success(self):
        good = mock.Mock()
        good.read.return_value = json.dumps({
            "choices": [{"message": {"content": "ok"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
        }).encode()
        good.__enter__ = lambda s: s
        good.__exit__ = lambda *a: False
        b = DirectAPIBackend(self._cfg())
        with mock.patch("urllib.request.urlopen",
                        side_effect=[http_error(429), http_error(429), good]):
            with mock.patch("time.sleep"):
                out = b.complete("hi")
        self.assertEqual(out["text"], "ok")

    def test_permanent_429_raises(self):
        b = DirectAPIBackend(self._cfg())

        def raise429(*a, **k):
            raise http_error(429)

        with mock.patch("urllib.request.urlopen", side_effect=raise429):
            with mock.patch("time.sleep"), self.assertRaises(RateLimitError):
                b.complete("hi")

    def test_400_is_not_retried(self):
        b = DirectAPIBackend(self._cfg())
        calls = {"n": 0}

        def boom(*a, **k):
            calls["n"] += 1
            raise http_error(400)

        with mock.patch("urllib.request.urlopen", side_effect=boom):
            with self.assertRaises(BackendError):
                b.complete("hi")
        self.assertEqual(calls["n"], 1)


class TestOpenClawBackend(unittest.TestCase):
    def _cfg(self):
        cfg = mock.Mock()
        cfg.model = "gpt-oss-120b"
        cfg.openclaw_timeout_s = 60
        cfg.max_retries = 3
        return cfg

    def test_parses_json_envelope(self):
        payload = {
            "ok": True, "status": "ok", "final": "findings text",
            "payloads": [{"text": "findings text"}],
            "usage": {"input": 100, "output": 42},
        }
        proc = mock.Mock(returncode=0,
                         stdout=json.dumps(payload), stderr="")
        b = OpenClawBackend(self._cfg())
        with mock.patch.object(backends.shutil, "which", return_value="/usr/bin/openclaw"):
            with mock.patch.object(backends.subprocess, "run", return_value=proc):
                out = b.complete("research this")
        self.assertEqual(out["text"], "findings text")
        self.assertEqual(out["prompt_tokens"], 100)
        self.assertEqual(out["completion_tokens"], 42)

    def test_null_tokens_when_usage_absent(self):
        payload = {"ok": True, "status": "ok", "final": "text"}
        proc = mock.Mock(returncode=0, stdout=json.dumps(payload), stderr="")
        b = OpenClawBackend(self._cfg())
        with mock.patch.object(backends.shutil, "which", return_value="/usr/bin/openclaw"):
            with mock.patch.object(backends.subprocess, "run", return_value=proc):
                out = b.complete("x")
        self.assertIsNone(out["prompt_tokens"])
        self.assertIsNone(out["completion_tokens"])

    def test_failed_envelope_raises(self):
        payload = {"ok": False, "status": "error",
                   "error": "rate_limit 429 token_quota_exceeded"}
        proc = mock.Mock(returncode=0, stdout=json.dumps(payload),
                         stderr="status=429")
        b = OpenClawBackend(self._cfg())
        with mock.patch.object(backends.shutil, "which", return_value="/usr/bin/openclaw"):
            with mock.patch.object(backends.subprocess, "run", return_value=proc):
                with mock.patch("time.sleep"), self.assertRaises(RateLimitError):
                    b.complete("x")

    def test_missing_binary_unavailable(self):
        b = OpenClawBackend(self._cfg())
        with mock.patch.object(backends.shutil, "which", return_value=None):
            self.assertFalse(b.available())
            with self.assertRaises(BackendUnavailable):
                b.complete("x")


class TestStubBackend(unittest.TestCase):
    def test_deterministic(self):
        b = StubBackend(delay_s=0)
        a, c = b.complete("same prompt"), b.complete("same prompt")
        self.assertEqual(a["text"], c["text"])
        self.assertEqual(a["prompt_tokens"], c["prompt_tokens"])

    def test_always_available(self):
        self.assertTrue(StubBackend().available())

    def test_completion_shape(self):
        out = StubBackend(delay_s=0).complete("hello world")
        self.assertIn("text", out)
        self.assertIsInstance(out["prompt_tokens"], int)
        self.assertIsInstance(out["completion_tokens"], int)
        self.assertGreaterEqual(out["elapsed_s"], 0)


if __name__ == "__main__":
    unittest.main()
