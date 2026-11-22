"""Offline tests for swarm_sprint.config."""

import os
import unittest

from swarm_sprint.config import load_config


def clean_env(extra=None):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("SWARM_", "CEREBRAS_"))}
    env.update(extra or {})
    return env


class TestConfigDefaults(unittest.TestCase):
    def test_model_default(self):
        cfg = load_config(clean_env())
        self.assertEqual(cfg.model, "gpt-oss-120b")

    def test_agents_default(self):
        cfg = load_config(clean_env())
        self.assertEqual(cfg.agents, 10)

    def test_backend_default(self):
        cfg = load_config(clean_env())
        self.assertEqual(cfg.backend, "openclaw")

    def test_base_url_default(self):
        cfg = load_config(clean_env())
        self.assertEqual(cfg.base_url, "https://api.cerebras.ai/v1")

    def test_api_key_absent(self):
        cfg = load_config(clean_env())
        self.assertIsNone(cfg.api_key)


class TestConfigOverrides(unittest.TestCase):
    def test_env_overrides(self):
        cfg = load_config(clean_env({
            "SWARM_MODEL": "moonshotai-kimi-k3.1-pro-trial",
            "SWARM_AGENTS": "5",
            "SWARM_BACKEND": "stub",
            "CEREBRAS_BASE_URL": "https://example.test/v1",
            "CEREBRAS_API_KEY": "sk-test-dummy",
        }))
        self.assertEqual(cfg.model, "moonshotai-kimi-k3.1-pro-trial")
        self.assertEqual(cfg.agents, 5)
        self.assertEqual(cfg.backend, "stub")
        self.assertEqual(cfg.base_url, "https://example.test/v1")
        self.assertEqual(cfg.api_key, "sk-test-dummy")

    def test_cli_overrides_beat_env(self):
        cfg = load_config(clean_env({"SWARM_AGENTS": "7", "SWARM_BACKEND": "direct"}),
                          agents=3, backend="stub")
        self.assertEqual(cfg.agents, 3)
        self.assertEqual(cfg.backend, "stub")

    def test_bad_agents_rejected(self):
        with self.assertRaises(ValueError):
            load_config(clean_env({"SWARM_AGENTS": "zero"}))

    def test_bad_backend_rejected(self):
        with self.assertRaises(ValueError):
            load_config(clean_env({"SWARM_BACKEND": "bogus"}))


if __name__ == "__main__":
    unittest.main()
