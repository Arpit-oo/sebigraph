"""One OpenAI-compatible chat client for every arm, with a disk cache keyed by request hash.

`make eval` replays from benchmark/llm_cache (no network, no cost). `make eval-fresh` sets
SEBIGRAPH_CACHE=refresh and re-calls the model. Token usage is stored with each cached
reply so cost per question is reproducible from the cache alone.

Env:
  SEBIGRAPH_LLM_BASE_URL   OpenAI-compatible base URL (default https://api.openai.com/v1)
  SEBIGRAPH_LLM_MODEL      model id, pinned (default gpt-4.1-mini-2025-04-14)
  SEBIGRAPH_LLM_API_KEY    key (falls back to OPENAI_API_KEY)
  SEBIGRAPH_PRICE_IN/OUT   USD per million input/output tokens, for cost reporting
  SEBIGRAPH_CACHE          "use" (default), "refresh", or "only" (fail on cache miss)
  SEBIGRAPH_SEED           sampling seed (default 0); other seeds give replicate runs with their own cache keys
  SEBIGRAPH_CACHE_WRITE    directory for new replies (default: the benchmark cache). The web app points this
                           elsewhere so visitor questions never land in the committed benchmark cache.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from .config import CACHE, write_atomic

BASE_URL = os.environ.get("SEBIGRAPH_LLM_BASE_URL", "https://api.openai.com/v1")
MODEL = os.environ.get("SEBIGRAPH_LLM_MODEL", "gpt-4.1-mini-2025-04-14")
PRICE_IN = float(os.environ.get("SEBIGRAPH_PRICE_IN", "0.40"))
PRICE_OUT = float(os.environ.get("SEBIGRAPH_PRICE_OUT", "1.60"))
CACHE_MODE = os.environ.get("SEBIGRAPH_CACHE", "use")
SEED = int(os.environ.get("SEBIGRAPH_SEED", "0"))  # replicate runs use seeds 1, 2, ...
WRITE_CACHE = Path(os.environ.get("SEBIGRAPH_CACHE_WRITE", str(CACHE)))


@dataclass
class Reply:
    text: str
    input_tokens: int
    output_tokens: int
    latency_s: float  # latency of the original (uncached) call
    cached: bool

    @property
    def cost_usd(self) -> float:
        return (self.input_tokens * PRICE_IN + self.output_tokens * PRICE_OUT) / 1e6


_client = None


def _get_client():
    global _client
    if _client is None:
        if os.environ.get("SEBIGRAPH_ALLOW_LLM") != "1":
            raise RuntimeError(
                "LLM calls are disabled. Set SEBIGRAPH_ALLOW_LLM=1 to allow sending prompts to the provider."
            )
        key = os.environ.get("SEBIGRAPH_LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
        if not key:
            raise RuntimeError("Set SEBIGRAPH_LLM_API_KEY (or OPENAI_API_KEY), or run with a filled cache.")
        from openai import OpenAI

        # Bounded: a hung provider must not hold a web worker for minutes. Retries are ours (below), not the SDK's.
        _client = OpenAI(base_url=BASE_URL, api_key=key, timeout=30.0, max_retries=0)
    return _client


def build_request(system: str, user: str, *, model: str = MODEL, json_mode: bool = True, max_tokens: int = 600) -> dict:
    request = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0,
        "seed": SEED,
        "max_tokens": max_tokens,
    }
    if json_mode:
        request["response_format"] = {"type": "json_object"}
    return request


def request_key(request: dict) -> str:
    """Cache file name for a request: SHA-256 of its canonical JSON."""
    return hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()


def chat(
    system: str, user: str, *, model: str = MODEL, json_mode: bool = True, max_tokens: int = 600, offline: bool = False
) -> Reply:
    """`offline=True`: answer from the cache or raise, never call the provider (web app over its budget)."""
    request = build_request(system, user, model=model, json_mode=json_mode, max_tokens=max_tokens)
    key = request_key(request)
    rel = Path(key[:2]) / f"{key}.json"
    if CACHE_MODE != "refresh":
        for d in dict.fromkeys((CACHE, WRITE_CACHE)):
            if (d / rel).exists():
                c = json.loads((d / rel).read_text(encoding="utf-8"))
                return Reply(c["text"], c["input_tokens"], c["output_tokens"], c["latency_s"], cached=True)
    if CACHE_MODE == "only" or offline:
        raise RuntimeError(f"cache miss in SEBIGRAPH_CACHE=only mode: {key}")

    client = _get_client()  # raises at once when calls are disabled or no key is set: nothing to retry
    import openai

    t0 = time.perf_counter()
    for attempt in range(3):
        try:
            resp = client.chat.completions.create(**request)
            break
        except (openai.APIConnectionError, openai.RateLimitError, openai.InternalServerError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    latency = time.perf_counter() - t0
    usage = resp.usage
    reply = Reply(resp.choices[0].message.content or "", usage.prompt_tokens, usage.completion_tokens, latency, False)
    write_atomic(
        WRITE_CACHE / rel,
        json.dumps(
            {
                "model": resp.model,
                "text": reply.text,
                "input_tokens": reply.input_tokens,
                "output_tokens": reply.output_tokens,
                "latency_s": latency,
            }
        ),
    )
    return reply
