"""Offline tests for swarm_sprint.splitter."""

import unittest

from swarm_sprint.splitter import parse_numbered_list, split_question


class FakeBackend:
    """Minimal fake: returns a canned completion dict."""

    name = "fake"

    def __init__(self, text=None, exc=None):
        self.text = text
        self.exc = exc
        self.calls = 0

    def complete(self, prompt):
        self.calls += 1
        if self.exc is not None:
            raise self.exc
        return {"text": self.text, "prompt_tokens": 10,
                "completion_tokens": 20, "elapsed_s": 0.01}


class TestParseNumberedList(unittest.TestCase):
    def test_basic(self):
        out = parse_numbered_list("1. What is X?\n2. Who leads Y?\n3. How does Z work?")
        self.assertEqual(out, ["What is X?", "Who leads Y?", "How does Z work?"])

    def test_variants_and_noise(self):
        text = ("Sure! Here are the sub-questions:\n"
                "1) First question?\n"
                "2. **Second question?**\n"
                "3) \"Third question?\"\n"
                "Hope that helps!")
        out = parse_numbered_list(text)
        self.assertEqual(out, ["First question?", "Second question?", "Third question?"])

    def test_dedup_keeps_order(self):
        out = parse_numbered_list("1. Same?\n2. Same?\n3. Different?")
        self.assertEqual(out, ["Same?", "Different?"])


class TestSplitQuestion(unittest.TestCase):
    def test_model_split(self):
        text = "\n".join(f"{i}. Sub-question number {i}?" for i in range(1, 6))
        out = split_question("Big question?", 5, FakeBackend(text=text))
        self.assertEqual(out, [f"Sub-question number {i}?" for i in range(1, 6)])

    def test_truncates_extra(self):
        text = "\n".join(f"{i}. Q{i}?" for i in range(1, 9))
        out = split_question("Big question?", 5, FakeBackend(text=text))
        self.assertEqual(len(out), 5)

    def test_fallback_on_backend_error(self):
        out = split_question("Big question?", 7, FakeBackend(exc=RuntimeError("down")))
        self.assertEqual(len(out), 7)
        self.assertTrue(all(isinstance(q, str) and q for q in out))
        self.assertEqual(len(set(out)), 7)

    def test_fallback_on_unparseable(self):
        out = split_question("Big question?", 5, FakeBackend(text="no numbers here"))
        self.assertEqual(len(out), 5)
        self.assertEqual(len(set(out)), 5)

    def test_fallback_pads_partial_parse(self):
        out = split_question("Big question?", 5, FakeBackend(text="1. Only one?\n2. Two?"))
        self.assertEqual(len(out), 5)


if __name__ == "__main__":
    unittest.main()
