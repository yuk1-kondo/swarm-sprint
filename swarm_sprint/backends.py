"""LLM backends. One interface: complete(prompt) -> {text, prompt_tokens,
completion_tokens, elapsed_s}. Token fields are None when unavailable."""

import json
import random
import shutil
import subprocess
import time
import urllib.error
import urllib.request


class BackendError(Exception):
    """Non-retryable backend failure."""


class BackendUnavailable(BackendError):
    """Backend can't run at all (missing binary, missing key)."""


class TransientError(Exception):
    """Retryable failure (network, timeout, 5xx)."""


class RateLimitError(TransientError):
    """HTTP 429 / provider rate limit."""


_RETRY_WORDS = ("429", "rate_limit", "rate limit", "too_many", "quota",
                "timeout", "timed out", "unavailable", "overloaded",
                "connection", "econnreset", "socket hang up")


def _looks_retryable(message: str) -> bool:
    msg = message.lower()
    return any(w in msg for w in _RETRY_WORDS)


def with_retries(fn, attempts, base_delay_s=1.0):
    """Run fn(); retry TransientError with exponential backoff + jitter."""
    for i in range(attempts):
        try:
            return fn()
        except TransientError:
            if i == attempts - 1:
                raise
            time.sleep(base_delay_s * (2 ** i) + random.uniform(0, 0.25))


class Backend:
    name = "backend"

    def available(self):
        return True

    def unavailable_reason(self):
        return None

    def complete(self, prompt):
        raise NotImplementedError


class OpenClawBackend(Backend):
    """Drives one `openclaw agent exec` headless turn per prompt."""

    name = "openclaw"

    def __init__(self, config):
        self.model = config.model
        self.timeout_s = config.openclaw_timeout_s
        self.max_retries = config.max_retries

    def available(self):
        return shutil.which("openclaw") is not None

    def unavailable_reason(self):
        return "openclaw CLI not found on PATH"

    def _once(self, prompt):
        cmd = ["openclaw", "agent", "exec", "--message-file", "-", "--json",
               "--model", f"cerebras/{self.model}",
               "--timeout", str(int(self.timeout_s))]
        try:
            proc = subprocess.run(
                cmd, input=prompt, capture_output=True, text=True,
                timeout=self.timeout_s + 60)
        except subprocess.TimeoutExpired:
            raise TransientError("openclaw call timed out")
        stderr_tail = (proc.stderr or "")[-800:]
        envelope = self._parse_stdout(proc.stdout)
        if envelope is None:
            err = stderr_tail or (proc.stdout or "")[-400:] or "no output"
            raise self._classify(f"unparseable openclaw output: {err}")
        if not envelope.get("ok") or envelope.get("status") != "ok":
            err = (envelope.get("error") or envelope.get("message")
                   or envelope.get("failoverReason") or stderr_tail
                   or f"status={envelope.get('status')}")
            raise self._classify(f"openclaw run failed: {err}")
        text = envelope.get("final") or "".join(
            p.get("text", "") for p in envelope.get("payloads", []))
        if not text:
            raise BackendError("openclaw returned empty response")
        usage = envelope.get("usage") or {}
        return {
            "text": text,
            "prompt_tokens": usage.get("input"),
            "completion_tokens": usage.get("output"),
        }

    @staticmethod
    def _parse_stdout(stdout):
        """stdout should be a JSON envelope; tolerate stray lines around it."""
        if not stdout:
            return None
        try:
            return json.loads(stdout)
        except json.JSONDecodeError:
            pass
        start = stdout.find("\n{") + 1
        if start > 0:
            try:
                return json.loads(stdout[start:])
            except json.JSONDecodeError:
                pass
        return None

    @staticmethod
    def _classify(message):
        if "429" in message or "rate_limit" in message or "too_many" in message:
            return RateLimitError(message)
        if _looks_retryable(message):
            return TransientError(message)
        return BackendError(message)

    def complete(self, prompt):
        if not self.available():
            raise BackendUnavailable(self.unavailable_reason())
        started = time.monotonic()
        out = with_retries(lambda: self._once(prompt), self.max_retries)
        out["elapsed_s"] = time.monotonic() - started
        return out


class DirectAPIBackend(Backend):
    """POSTs to the OpenAI-compatible Cerebras chat completions endpoint."""

    name = "direct"

    def __init__(self, config):
        self.model = config.model
        self.base_url = config.base_url.rstrip("/")
        self.api_key = config.api_key
        self.timeout_s = config.request_timeout_s
        self.max_retries = config.max_retries

    def available(self):
        return self.api_key is not None

    def unavailable_reason(self):
        return "CEREBRAS_API_KEY is not set"

    def _once(self, prompt):
        body = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
        }).encode()
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=body,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            detail = e.read()[:300].decode(errors="replace") if e.fp else str(e)
            e.close()
            if e.code == 429:
                raise RateLimitError(f"HTTP 429: {detail}")
            if e.code >= 500:
                raise TransientError(f"HTTP {e.code}: {detail}")
            raise BackendError(f"HTTP {e.code}: {detail}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise TransientError(f"connection error: {e}")
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        return {
            "text": text,
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
        }

    def complete(self, prompt):
        if not self.available():
            raise BackendUnavailable(self.unavailable_reason())
        started = time.monotonic()
        out = with_retries(lambda: self._once(prompt), self.max_retries)
        out["elapsed_s"] = time.monotonic() - started
        return out


class StubBackend(Backend):
    """Deterministic offline stand-in for tests and the demo."""

    name = "stub"

    def __init__(self, delay_s=0.05):
        self.delay_s = delay_s

    def complete(self, prompt):
        started = time.monotonic()
        time.sleep(self.delay_s)
        low = prompt.lower()
        if "split the research question" in low or "numbered list" in low:
            text = "\n".join(
                f"{i}. [stub] Simulated sub-question angle {i}?"
                for i in range(1, 11))
        elif "briefing" in low or "tl;dr" in low:
            text = ("## TL;DR\n\n[stub] Simulated synthesis of agent "
                    "findings.\n\n## Key Findings\n\n- [stub] Finding A\n"
                    "- [stub] Finding B\n\n## Open Questions\n\n- [stub] "
                    "What would a real model say?")
        else:
            text = f"[stub] Deterministic findings for: {prompt[:120]}"
        return {
            "text": text,
            "prompt_tokens": max(1, len(prompt.split())),
            "completion_tokens": max(1, len(text.split())),
            "elapsed_s": time.monotonic() - started,
        }


def make_backend(config):
    if config.backend == "openclaw":
        return OpenClawBackend(config)
    if config.backend == "direct":
        return DirectAPIBackend(config)
    return StubBackend()
