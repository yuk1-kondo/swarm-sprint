"""Merge successful agent findings into one executive briefing."""

_MAX_FINDING_CHARS = 4000


def _fallback_briefing(results, error=None):
    lines = ["## Executive Briefing (fallback — raw findings)"]
    if error:
        lines += ["", f"_Synthesis call failed: {error}_", ""]
    ok = [r for r in results if r["status"] == "ok"]
    if not ok:
        lines.append("No agent produced findings; the run failed.")
    for r in ok:
        lines += ["", f"### Agent {r['index'] + 1} — {r['sub_question']}", "",
                  r["text"]]
    return "\n".join(lines)


def synthesize(question, results, backend):
    """One backend call -> Markdown briefing. Falls back to concatenated
    findings so a report always exists."""
    ok = [r for r in results if r["status"] == "ok"]
    if not ok or backend is None:
        return _fallback_briefing(results)
    findings = "\n\n".join(
        f"### Agent {r['index'] + 1} — {r['sub_question']}\n"
        f"{r['text'][:_MAX_FINDING_CHARS]}" for r in ok)
    prompt = (
        "You are a research editor. Below are findings from parallel research "
        "agents answering one research question. Merge them into a single "
        "executive briefing in Markdown with EXACTLY these sections: "
        "'## TL;DR' (3-5 sentences), '## Key Findings' (bullets), "
        "'## Details' (grouped by theme), '## Open Questions' (bullets). "
        "Be concise, deduplicate, note disagreements between agents.\n\n"
        f"Research question: {question}\n\nFindings:\n{findings}")
    try:
        text = backend.complete(prompt)["text"]
    except Exception as e:
        return _fallback_briefing(results, error=str(e)[:300])
    return text or _fallback_briefing(results)
