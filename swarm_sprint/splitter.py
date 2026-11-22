"""Split one research question into exactly N distinct sub-questions."""

import re

_NUM_RE = re.compile(r"^\s*(?:[-*]\s*)?(\d+)[\.\):\-]\s+(.*)$")

_ANGLES = [
    "background and current state of the field",
    "key companies, organizations, and actors",
    "core technical approaches and how they compare",
    "main engineering challenges and bottlenecks",
    "economics, costs, and unit economics",
    "regulatory, policy, and market context",
    "recent breakthroughs and momentum",
    "risks, criticisms, and counterarguments",
    "future outlook and realistic timelines",
    "what a newcomer most needs to know",
]

_STRIP_CHARS = "*`\"'"


def parse_numbered_list(text):
    """Extract numbered-list items from model output. Tolerates preamble,
    markdown bold/italics, and quotes. Dedupes, keeps order."""
    if not text:
        return []
    items, seen = [], set()
    for line in text.splitlines():
        m = _NUM_RE.match(line)
        if not m:
            continue
        item = m.group(2).strip().strip(_STRIP_CHARS).strip()
        if item and item.lower() not in seen:
            seen.add(item.lower())
            items.append(item)
    return items


def _template_split(question, n, start_index=0):
    """Deterministic split so the pipeline always runs."""
    out = []
    for i in range(n):
        angle = _ANGLES[(start_index + i) % len(_ANGLES)]
        cycle = (start_index + i) // len(_ANGLES)
        suffix = f" (part {cycle + 1})" if cycle else ""
        out.append(f"In the context of the research question "
                   f"{question!r}, investigate: {angle}{suffix}.")
    return out


def split_question(question, n, backend=None):
    """Ask the model for N distinct sub-questions; fall back to a template
    split if the call fails or parsing yields too few items."""
    items = []
    if backend is not None:
        prompt = (
            "You are a research planner. Split the research question below "
            f"into exactly {n} distinct, non-overlapping sub-questions that "
            "together cover it. Output ONLY a numbered list of the "
            f"sub-questions, one per line, no preamble.\n\n"
            f"Research question: {question}")
        try:
            items = parse_numbered_list(backend.complete(prompt)["text"])
        except Exception:
            items = []
    if len(items) >= n:
        return items[:n]
    missing = n - len(items)
    return items + _template_split(question, missing, start_index=len(items))
