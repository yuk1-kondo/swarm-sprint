"""Offline tests for swarm_sprint.report."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from swarm_sprint.report import write_outputs


def fake_results():
    return [
        {"index": 0, "sub_question": "q0?", "status": "ok", "text": "a0",
         "prompt_tokens": 10, "completion_tokens": 20, "elapsed_s": 1.0,
         "tps": 20.0, "error": None},
        {"index": 1, "sub_question": "q1?", "status": "failed", "text": None,
         "prompt_tokens": None, "completion_tokens": None, "elapsed_s": 0.5,
         "tps": None, "error": "boom"},
    ]


def fake_config():
    cfg = mock.Mock()
    cfg.model = "gpt-oss-120b"
    cfg.agents = 2
    cfg.backend = "stub"
    cfg.base_url = "https://api.cerebras.ai/v1"
    return cfg


class TestWriteOutputs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.paths = write_outputs(
            out_dir=self.out, question="Big question?",
            config=fake_config(), results=fake_results(),
            briefing="# Briefing\nTLDR", wall_clock_s=3.0)

    def tearDown(self):
        self.tmp.cleanup()

    def test_files_created(self):
        self.assertTrue(self.paths["report_md"].is_file())
        self.assertTrue(self.paths["run_json"].is_file())

    def test_run_json_fields(self):
        data = json.loads(self.paths["run_json"].read_text())
        self.assertEqual(data["question"], "Big question?")
        self.assertEqual(data["config"]["model"], "gpt-oss-120b")
        self.assertEqual(data["config"]["agents"], 2)
        self.assertEqual(data["config"]["backend"], "stub")
        self.assertEqual(len(data["agents"]), 2)
        self.assertEqual(data["agents"][1]["status"], "failed")
        self.assertEqual(data["agents"][1]["error"], "boom")
        totals = data["totals"]
        self.assertEqual(totals["wall_clock_s"], 3.0)
        self.assertAlmostEqual(totals["serial_equivalent_s"], 1.5)
        self.assertAlmostEqual(totals["speedup"], 0.5)
        self.assertEqual(totals["agents_ok"], 1)
        self.assertEqual(totals["agents_failed"], 1)
        self.assertEqual(totals["total_completion_tokens"], 20)

    def test_report_md_sections(self):
        text = self.paths["report_md"].read_text()
        self.assertIn("Big question?", text)
        self.assertIn("TLDR", text)
        self.assertIn("q0?", text)
        self.assertIn("Agent", text)
        self.assertIn("failed", text)
        # metrics table + totals
        self.assertIn("|", text)
        self.assertIn("speedup", text.lower())


if __name__ == "__main__":
    unittest.main()
