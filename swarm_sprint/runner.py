"""Run N research agents concurrently, one per sub-question."""

import time
from concurrent.futures import ThreadPoolExecutor

_MAX_ERROR_LEN = 300


def _run_one(index, sub_question, backend):
    started = time.monotonic()
    try:
        out = backend.complete(sub_question)
        elapsed = out["elapsed_s"]
        completion = out.get("completion_tokens")
        return {
            "index": index,
            "sub_question": sub_question,
            "status": "ok",
            "text": out["text"],
            "prompt_tokens": out.get("prompt_tokens"),
            "completion_tokens": completion,
            "elapsed_s": elapsed,
            "tps": (completion / elapsed
                    if completion and elapsed > 0 else None),
            "error": None,
        }
    except Exception as e:
        return {
            "index": index,
            "sub_question": sub_question,
            "status": "failed",
            "text": None,
            "prompt_tokens": None,
            "completion_tokens": None,
            "elapsed_s": time.monotonic() - started,
            "tps": None,
            "error": str(e)[:_MAX_ERROR_LEN],
        }


def run_agents(sub_questions, backend):
    """One agent per sub-question, all in parallel. A failed agent is marked
    'failed' and never kills the run."""
    n = len(sub_questions)
    with ThreadPoolExecutor(max_workers=max(1, n)) as pool:
        results = list(pool.map(
            lambda i: _run_one(i, sub_questions[i], backend), range(n)))
    results.sort(key=lambda r: r["index"])
    return results
