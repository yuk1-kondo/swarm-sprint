# Build Brief: Swarm Sprint — 10-Agent Parallel Research on Cerebras

You are building the core scaffold of "Swarm Sprint", a hackathon project for the
Cerebras x Kimi K3.1 Pro Hackathon. Work in this repository (~/swarm-sprint).
Read this whole brief before writing code.

## Concept

One research question goes in. The system splits it into N sub-questions
(default 10), runs one research agent per sub-question IN PARALLEL against the
Cerebras API, then a synthesis pass merges the findings into a single briefing.
The product's point is speed x parallelism: 10 agents returning at once because
the model is fast. A run must produce (a) a Markdown briefing report and
(b) a run.json with per-agent timing / token / TPS metrics that prove the
parallel speedup.

## Hard constraints

- **Python standard library ONLY.** No pip installs, no third-party imports.
  Use `urllib.request` for HTTP, `concurrent.futures.ThreadPoolExecutor` for
  parallelism, `argparse`, `json`, `time`, `unittest`.
- **Never hardcode, print, log, or commit any API key.** The Cerebras key is
  read from the environment variable `CEREBRAS_API_KEY` at runtime only. If it
  is absent, the direct-API backend must report itself unavailable (clear
  message), never crash the whole program and never go hunting for keys in
  other applications' data stores.
- **429 tolerance:** the participant rate limits are tight (100 RPM / 100K TPM)
  and HTTP 429 responses WILL happen. Every API call gets bounded retries with
  exponential backoff. One agent failing must never kill the run: mark it
  failed in the outputs and continue with the rest.
- Keep the code small and readable. This is a 24-hour hackathon scaffold, not
  an enterprise system.

## Configuration (single config point)

All runtime knobs come from environment variables, read in ONE place
(e.g. `swarm_sprint/config.py`):

- `SWARM_MODEL` — model ID for every agent and the synthesis pass.
  **Default: `gpt-oss-120b`** (the model reachable right now for smoke tests).
  At the event start it will be switched by env var alone to
  `moonshotai-kimi-k3.1-pro-trial`. No code change may be needed to swap it.
- `SWARM_AGENTS` — number of parallel agents. Default 10, must work with 5–10.
- `SWARM_BACKEND` — `openclaw` (default) or `direct` or `stub`.
- `CEREBRAS_BASE_URL` — default `https://api.cerebras.ai/v1`.
- `CEREBRAS_API_KEY` — secret, env only (see constraints).

## Architecture

Pipeline: **splitter → parallel runners → synthesis → report**.

Suggested layout (you may adjust names, keep the spirit):

- `swarm_sprint/__init__.py`
- `swarm_sprint/config.py` — env config above.
- `swarm_sprint/backends.py` — three backends behind one interface:
  `complete(prompt: str) -> {text, prompt_tokens, completion_tokens, elapsed_s}`.
  - **OpenClawBackend (PRIMARY — this is the hackathon's required harness):**
    drives an agent by shelling out to the locally installed OpenClaw CLI
    (`openclaw`, on PATH) once per prompt, capturing its text output, with a
    per-call timeout. Token counts may be unavailable from the CLI; then report
    them as null and compute TPS as null for that agent — be honest, don't
    fabricate numbers.
  - **DirectAPIBackend (fallback):** POSTs to `{CEREBRAS_BASE_URL}/chat/completions`
    (OpenAI-compatible) with `model=SWARM_MODEL`, `Authorization: Bearer
    $CEREBRAS_API_KEY`, parses `usage` for token counts. Same retry/backoff
    policy for 429/5xx.
  - **StubBackend (offline):** returns canned deterministic text and fake usage
    after a tiny sleep. Used by tests and the offline demo. No network.
- `swarm_sprint/splitter.py` — asks the model (via the configured backend) to
  split the research question into exactly N distinct sub-questions (numbered
  list prompt, robust parsing). If the model call fails or parsing fails, fall
  back to a deterministic template split so the pipeline still runs.
- `swarm_sprint/runner.py` — runs the N sub-questions concurrently
  (ThreadPoolExecutor, max_workers = N), collecting per-agent results:
  sub-question, status (ok/failed), elapsed seconds, token counts, TPS
  (completion_tokens / elapsed_s when both known), error message if failed.
- `swarm_sprint/synthesize.py` — one backend call that merges all successful
  agent findings into an executive briefing (structured Markdown: TL;DR,
  key findings, details, open questions). If synthesis fails, fall back to
  concatenating the agent findings under headings — the report must still exist.
- `swarm_sprint/report.py` — writes:
  - `report.md`: title, original question, the synthesis briefing, a
    per-agent findings section, and a metrics table (agent #, elapsed s,
    tokens, TPS, status) plus totals: wall-clock seconds for the whole run,
    sum of agent elapsed seconds (the "serial equivalent"), and the parallel
    speedup ratio.
  - `run.json`: machine-readable version of all of the above metrics
    (config used — model, agent count, backend — per-agent records, totals).
- `swarm.py` (repo root) — CLI entry point:
  `python3 swarm.py "your research question" [--agents 10] [--backend openclaw|direct|stub] [--out DIR]`
  Default output dir: `runs/<timestamp>/` containing report.md and run.json.
  Also `--demo` runs the built-in demo question (below).

## Demo question

Built-in demo (used with `--demo`):
"The state of solid-state batteries for electric vehicles in 2026: technology
readiness, leading companies, manufacturing challenges, cost outlook, and
realistic timelines to mass adoption."
It must run end-to-end with the stub backend fully offline.

## Tests (offline smoke tests)

`tests/` using stdlib `unittest`, runnable as `python3 -m unittest discover -s tests -v`
with NO network and NO API key. Cover at least:
- config defaults (SWARM_MODEL default is gpt-oss-120b; env override works),
- splitter fallback produces exactly N sub-questions,
- runner with StubBackend returns N results and aggregates metrics,
- report writer creates report.md and run.json with the expected fields,
- a simulated 429-then-success backend eventually succeeds (retry logic),
- a permanently failing agent is marked failed and the run still completes.

Run the tests and make them pass before committing.

## README

Write an honest README.md: what Swarm Sprint is, the pipeline diagram in text,
how to run (CLI examples incl. `--demo` and the stub backend), configuration
table (env vars), how the OpenClaw-driven mode works vs the direct fallback,
the model-swap note for the event (`SWARM_MODEL=moonshotai-kimi-k3.1-pro-trial`),
and a candid "Implemented vs not yet" section — e.g. NOT implemented: live web
search for agents (they answer from model knowledge), the visual tile
dashboard UI (CLI + Markdown report only for now), agent-to-agent debate.
Do not claim anything exists that doesn't.

## Definition of done for this session

1. All files above in place; `python3 swarm.py --demo --backend stub` runs
   end-to-end and produces report.md + run.json.
2. `python3 -m unittest discover -s tests` passes.
3. A real-backend smoke run is NOT required (rate limits); if you attempt one
   and it 429s, that is acceptable — note it in the README status section
   rather than retrying forever.
4. `git add -A && git commit` with a clear message like
   "Swarm Sprint scaffold: parallel Cerebras research pipeline".
5. Print a short summary of what you built and the test results at the end.
