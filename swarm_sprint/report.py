"""Write report.md and run.json for a completed run."""

import json
from datetime import datetime, timezone


def _totals(results, wall_clock_s):
    ok = sum(1 for r in results if r["status"] == "ok")
    serial = sum(r["elapsed_s"] for r in results)
    speedup = serial / wall_clock_s if wall_clock_s > 0 else None
    return {
        "wall_clock_s": round(wall_clock_s, 3),
        "serial_equivalent_s": round(serial, 3),
        "speedup": round(speedup, 3) if speedup is not None else None,
        "agents_ok": ok,
        "agents_failed": len(results) - ok,
        "total_prompt_tokens": sum(
            r["prompt_tokens"] or 0 for r in results) or None,
        "total_completion_tokens": sum(
            r["completion_tokens"] or 0 for r in results) or None,
    }


def _fmt(value, digits=2):
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _report_md(question, config, results, briefing, totals):
    lines = [
        "# Swarm Sprint Report",
        "",
        f"**Research question:** {question}",
        "",
        f"- Model: `{config.model}`",
        f"- Backend: `{config.backend}`",
        f"- Agents: {config.agents}",
        f"- Generated: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        "",
        "## Executive Briefing",
        "",
        briefing,
        "",
        "## Agent Findings",
    ]
    for r in results:
        lines += ["", f"### Agent {r['index'] + 1} — {r['sub_question']}", ""]
        if r["status"] == "ok":
            lines.append(r["text"])
        else:
            lines.append(f"_failed: {r['error']}_")
    lines += [
        "",
        "## Metrics",
        "",
        "| Agent | Status | Elapsed (s) | Prompt tok | Completion tok | TPS |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r['index'] + 1} | {r['status']} | {_fmt(r['elapsed_s'])} "
            f"| {_fmt(r['prompt_tokens'], 0)} "
            f"| {_fmt(r['completion_tokens'], 0)} | {_fmt(r['tps'])} |")
    lines += [
        "",
        "### Totals",
        "",
        f"- Wall-clock: {totals['wall_clock_s']} s",
        f"- Serial equivalent (sum of agent times): "
        f"{totals['serial_equivalent_s']} s",
        f"- Parallel speedup: {_fmt(totals['speedup'])}x",
        f"- Agents ok / failed: {totals['agents_ok']} / "
        f"{totals['agents_failed']}",
    ]
    return "\n".join(lines) + "\n"


def write_outputs(out_dir, question, config, results, briefing, wall_clock_s):
    out_dir.mkdir(parents=True, exist_ok=True)
    totals = _totals(results, wall_clock_s)
    report_md = out_dir / "report.md"
    run_json = out_dir / "run.json"
    report_md.write_text(
        _report_md(question, config, results, briefing, totals))
    run_json.write_text(json.dumps({
        "question": question,
        "generated_at": datetime.now(timezone.utc).isoformat(
            timespec="seconds"),
        "config": {
            "model": config.model,
            "agents": config.agents,
            "backend": config.backend,
            "base_url": config.base_url,
        },
        "agents": results,
        "totals": totals,
        "briefing": briefing,
    }, indent=2) + "\n")
    return {"report_md": report_md, "run_json": run_json}
