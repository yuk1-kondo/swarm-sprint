# Swarm Sprint

One research question in → N research agents in parallel → one executive
briefing out. Built for the Cerebras x Kimi K3.1 Pro Hackathon to show off
what a fast model makes possible: 10 agents answering at once, with the
metrics to prove the parallel speedup.

**Pure Python standard library.** No pip installs, no dependencies.

## Pipeline

```
research question
      │
      ▼
  splitter ────────────── model splits the question into N sub-questions
      │                    (deterministic template fallback if it fails)
      ▼
 parallel runners ─────── ThreadPoolExecutor, one agent per sub-question,
      │                    all calls concurrent, each timed + token-counted
      ▼
  synthesis ───────────── one model call merges findings into a briefing
      │                    (concatenated-findings fallback if it fails)
      ▼
  report ──────────────── report.md + run.json
```

## Quick start

```bash
# Fully offline demo — no API key, no network
python3 swarm.py --demo --backend stub

# Your own question via the OpenClaw harness (primary mode)
python3 swarm.py "your research question"

# Fewer agents
python3 swarm.py "your research question" --agents 5 --backend openclaw

# Direct Cerebras API (needs CEREBRAS_API_KEY in the environment)
export CEREBRAS_API_KEY=...
python3 swarm.py "your research question" --backend direct
```

Each run writes `report.md` (briefing + per-agent findings + metrics table)
and `run.json` (machine-readable config, per-agent timing/token/TPS,
totals) to `runs/<timestamp>/` or the `--out` directory.

## Configuration

All knobs are environment variables; everything is read in
`swarm_sprint/config.py`.

| Variable | Default | Meaning |
|---|---|---|
| `SWARM_MODEL` | `gpt-oss-120b` | Model ID for agents + synthesis |
| `SWARM_AGENTS` | `10` | Number of parallel agents (tested 5–10) |
| `SWARM_BACKEND` | `openclaw` | `openclaw` \| `direct` \| `stub` |
| `CEREBRAS_BASE_URL` | `https://api.cerebras.ai/v1` | API endpoint (direct backend) |
| `CEREBRAS_API_KEY` | — | API key. Env only; never printed or stored |
| `SWARM_REQUEST_TIMEOUT_S` | `120` | Per-request timeout (direct backend) |
| `SWARM_OPENCLAW_TIMEOUT_S` | `300` | Per-agent deadline (openclaw backend) |
| `SWARM_MAX_RETRIES` | `4` | Retry attempts on 429/5xx/transient errors |

CLI flags `--agents` / `--backend` override the env vars.

### Model swap at the event

`gpt-oss-120b` is the model reachable today for smoke tests. At the event,
switch to Kimi by env var alone — no code change:

```bash
SWARM_MODEL=moonshotai-kimi-k3.1-pro-trial python3 swarm.py "question"
```

## Backends

- **`openclaw` (primary)** — the hackathon's required harness. Each agent is
  one `openclaw agent exec --message-file - --json --model cerebras/<model>`
  call, run headless with a per-call deadline. The JSON envelope carries the
  reply text plus `usage.input`/`usage.output` token counts; if a future CLI
  version omits usage, the agent's token/TPS fields are reported as `null`
  rather than fabricated.
- **`direct` (fallback)** — POSTs `{CEREBRAS_BASE_URL}/chat/completions`
  (OpenAI-compatible) with `Authorization: Bearer $CEREBRAS_API_KEY`. If the
  key is absent the backend reports itself unavailable and agents are marked
  failed — it never hunts for keys elsewhere and never crashes the run.
- **`stub`** — deterministic offline stand-in for tests and the demo.

Retries: every backend call gets bounded retries with exponential backoff +
jitter on 429/rate-limit and other transient failures (participant limits
are tight: 100 RPM / 100K TPM — 429s are expected). A permanently failing
agent is marked `failed` in the outputs and the run continues.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

39 tests, fully offline (stdlib `unittest` + `unittest.mock`): config
defaults/env overrides, splitter parsing + fallback, parallel runner
metrics + failed-agent handling, retry logic incl. 429-then-success,
report/run.json contents.

## Implemented vs not yet

**Implemented**

- splitter → parallel runners → synthesis → report pipeline
- three backends (openclaw / direct / stub) behind one interface
- bounded retry with exponential backoff on 429 and transient errors
- per-agent metrics: elapsed s, prompt/completion tokens, TPS, status;
  totals incl. serial-equivalent and parallel speedup ratio
- CLI with `--demo`, `--agents`, `--backend`, `--out`
- offline test suite

**Not yet**

- Live web search for agents — they answer from model knowledge only
- The visual tile dashboard UI — output is CLI + Markdown/JSON for now
- Agent-to-agent debate/critique passes
- Streaming progress display (agents are reported when done, not live)

## Status

- `python3 swarm.py --demo --backend stub` runs end-to-end offline.
- `python3 -m unittest discover -s tests` — 39 tests pass.
- `openclaw agent exec --model cerebras/gpt-oss-120b` verified working
  against the real backend during development; a second call immediately
  hit the expected HTTP 429 (`token_quota_exceeded`), which is exactly the
  condition the retry path handles. A full 10-agent live run was not
  attempted to stay under rate limits.


## Hackathon — Cerebras x Kimi K3.1 Pro

Swarm Sprint was built for the Cerebras x Kimi K3.1 Pro Hackathon: one
research question is split into sub-questions, researched by 10 agents in
parallel, and synthesized into a single executive briefing.

- **Model:** `moonshotai-kimi-k3.1-pro-trial` (Kimi K3.1 Pro on Cerebras),
  selected via `SWARM_MODEL` — no code change needed.
- **Harness:** OpenClaw is the primary backend (`--backend openclaw`). Each
  agent runs as a headless `openclaw agent exec` call with a per-agent
  deadline, and per-agent timing/token metrics are collected from its JSON
  envelope. A direct Cerebras API backend (`--backend direct`) is included
  as a fallback.

### Measured results (live runs at the event, 10 agents, demo question)

| Run | Backend | Agents OK | Wall clock | Parallel speedup | Aggregate TPS |
|---|---|---|---|---|---|
| Direct API | `direct` | 10/10 | 105.2 s | 3.86x | ~945 tok/s |
| OpenClaw harness | `openclaw` | 4/10 (rest timed out under endpoint congestion; run still completed end-to-end and produced a briefing) | 2,671 s | 3.60x | n/a (usage not returned) |

### Run it

```bash
# OpenClaw harness (primary)
SWARM_MODEL=moonshotai-kimi-k3.1-pro-trial python3 swarm.py "your research question"

# Direct Cerebras API (needs CEREBRAS_API_KEY in the environment)
SWARM_MODEL=moonshotai-kimi-k3.1-pro-trial python3 swarm.py "your research question" --backend direct

# Offline demo, no key required
python3 swarm.py --demo --backend stub
```
