#!/usr/bin/env python3
"""Swarm Sprint — one question in, N parallel research agents, one briefing.

Usage:
    python3 swarm.py "your research question" [options]
    python3 swarm.py --demo [--backend stub]
"""

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

from swarm_sprint.backends import make_backend
from swarm_sprint.config import BACKENDS, load_config
from swarm_sprint.report import write_outputs
from swarm_sprint.runner import run_agents
from swarm_sprint.splitter import split_question
from swarm_sprint.synthesize import synthesize

DEMO_QUESTION = ("The state of solid-state batteries for electric vehicles "
                 "in 2026: technology readiness, leading companies, "
                 "manufacturing challenges, cost outlook, and realistic "
                 "timelines to mass adoption.")


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="swarm", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("question", nargs="?", help="research question")
    ap.add_argument("--agents", type=int, default=None,
                    help="number of parallel agents (default: SWARM_AGENTS or 10)")
    ap.add_argument("--backend", choices=BACKENDS, default=None,
                    help="which backend drives the agents "
                         "(default: SWARM_BACKEND or openclaw)")
    ap.add_argument("--out", type=Path, default=None,
                    help="output dir (default: runs/<timestamp>/)")
    ap.add_argument("--demo", action="store_true",
                    help="run the built-in demo question")
    args = ap.parse_args(argv)

    question = DEMO_QUESTION if args.demo else args.question
    if not question:
        ap.error("a research question is required (or pass --demo)")

    try:
        config = load_config(agents=args.agents, backend=args.backend)
    except ValueError as e:
        ap.error(str(e))
    backend = make_backend(config)
    if not backend.available():
        print(f"warning: backend '{config.backend}' unavailable: "
              f"{backend.unavailable_reason()} — agents will be marked failed",
              file=sys.stderr)

    out_dir = args.out or (
        Path("runs") / datetime.now().strftime("%Y%m%d-%H%M%S"))

    started = time.monotonic()
    print(f"[swarm] splitting into {config.agents} sub-questions "
          f"(model={config.model}, backend={config.backend})")
    sub_questions = split_question(question, config.agents, backend)
    for i, q in enumerate(sub_questions, 1):
        print(f"  {i}. {q}")

    print(f"[swarm] launching {len(sub_questions)} agents in parallel")
    results = run_agents(sub_questions, backend)
    ok = sum(1 for r in results if r["status"] == "ok")
    print(f"[swarm] agents done: {ok} ok / {len(results) - ok} failed")

    print("[swarm] synthesizing briefing")
    briefing = synthesize(question, results, backend)

    wall = time.monotonic() - started
    paths = write_outputs(out_dir, question, config, results, briefing, wall)

    serial = sum(r["elapsed_s"] for r in results)
    speedup = serial / wall if wall > 0 else 0
    print(f"[swarm] wall {wall:.1f}s | serial-equiv {serial:.1f}s "
          f"| speedup {speedup:.1f}x")
    print(f"[swarm] report: {paths['report_md']}")
    print(f"[swarm] metrics: {paths['run_json']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
