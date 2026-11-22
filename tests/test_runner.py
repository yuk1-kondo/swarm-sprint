"""Offline tests for swarm_sprint.runner."""

import unittest

from swarm_sprint.backends import BackendUnavailable, StubBackend
from swarm_sprint.runner import run_agents


class FlakyBackend:
    """Fails for the indexes listed in `fail_on`, succeeds otherwise."""

    name = "flaky"

    def __init__(self, fail_on=()):
        self.fail_on = set(fail_on)
        self.calls = []

    def complete(self, prompt):
        self.calls.append(prompt)
        if any(f"idx{i}" in prompt for i in self.fail_on):
            raise BackendUnavailable("simulated outage")
        return {"text": f"answer for {prompt}", "prompt_tokens": 5,
                "completion_tokens": 10, "elapsed_s": 0.01}


class TestRunAgents(unittest.TestCase):
    def test_stub_returns_n_results(self):
        sub_qs = [f"sub-q {i}?" for i in range(5)]
        results = run_agents(sub_qs, StubBackend(delay_s=0.001))
        self.assertEqual(len(results), 5)
        self.assertTrue(all(r["status"] == "ok" for r in results))
        self.assertEqual([r["index"] for r in results], list(range(5)))

    def test_metrics_fields(self):
        results = run_agents(["q?"], StubBackend(delay_s=0.001))
        r = results[0]
        self.assertGreater(r["elapsed_s"], 0)
        self.assertEqual(r["sub_question"], "q?")
        self.assertIsNotNone(r["tps"])

    def test_failed_agent_marked_and_run_continues(self):
        sub_qs = [f"idx{i} question?" for i in range(4)]
        results = run_agents(sub_qs, FlakyBackend(fail_on={1}))
        self.assertEqual([r["status"] for r in results],
                         ["ok", "failed", "ok", "ok"])
        failed = results[1]
        self.assertEqual(failed["error"], "simulated outage")
        self.assertIsNone(failed["text"])

    def test_results_ordered_by_index(self):
        sub_qs = [f"q{i}?" for i in range(10)]
        results = run_agents(sub_qs, StubBackend(delay_s=0.001))
        self.assertEqual([r["index"] for r in results], list(range(10)))


if __name__ == "__main__":
    unittest.main()
