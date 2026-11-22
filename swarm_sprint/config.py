"""Single point where all runtime configuration is read from the environment."""

import os
from dataclasses import dataclass

DEFAULT_MODEL = "gpt-oss-120b"
DEFAULT_AGENTS = 10
DEFAULT_BACKEND = "openclaw"
DEFAULT_BASE_URL = "https://api.cerebras.ai/v1"
BACKENDS = ("openclaw", "direct", "stub")


@dataclass(frozen=True)
class Config:
    model: str
    agents: int
    backend: str
    base_url: str
    api_key: str | None
    request_timeout_s: float
    openclaw_timeout_s: float
    max_retries: int


def _positive_int(env, name, default):
    raw = env.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be an integer, got {raw!r}")
    if value < 1:
        raise ValueError(f"{name} must be >= 1, got {value}")
    return value


def _positive_float(env, name, default):
    raw = env.get(name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{name} must be a number, got {raw!r}")
    if value <= 0:
        raise ValueError(f"{name} must be > 0, got {value}")
    return value


def load_config(env=None, *, agents=None, backend=None):
    """Read config from `env` (defaults to os.environ). CLI args override env."""
    env = os.environ if env is None else env
    backend = backend or env.get("SWARM_BACKEND", DEFAULT_BACKEND)
    if backend not in BACKENDS:
        raise ValueError(f"SWARM_BACKEND must be one of {BACKENDS}, got {backend!r}")
    return Config(
        model=env.get("SWARM_MODEL", DEFAULT_MODEL),
        agents=agents or _positive_int(env, "SWARM_AGENTS", DEFAULT_AGENTS),
        backend=backend,
        base_url=env.get("CEREBRAS_BASE_URL", DEFAULT_BASE_URL),
        api_key=env.get("CEREBRAS_API_KEY") or None,
        request_timeout_s=_positive_float(env, "SWARM_REQUEST_TIMEOUT_S", 120.0),
        openclaw_timeout_s=_positive_float(env, "SWARM_OPENCLAW_TIMEOUT_S", 300.0),
        max_retries=_positive_int(env, "SWARM_MAX_RETRIES", 4),
    )
