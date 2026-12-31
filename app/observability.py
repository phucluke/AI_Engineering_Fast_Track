"""Request latency, token usage, estimated cost and tool traces. No secrets in records."""
from __future__ import annotations
from collections import deque
from contextvars import ContextVar
from typing import Any
import threading, time

# USD per 1M tokens. Training estimate for gpt-4o-mini / text-embedding-3-small.
PRICE = {
    "chat_in": 0.15,
    "chat_out": 0.60,
    "embed": 0.02,
}
_MAX = 200
_lock = threading.Lock()
_events: deque[dict[str, Any]] = deque(maxlen=_MAX)
_request: ContextVar[dict[str, Any] | None] = ContextVar("w7_request", default=None)

def begin_request(request_id: str, method: str, path: str) -> dict[str, Any]:
    ctx = {"request_id": request_id, "method": method, "path": path, "started": time.perf_counter(),
           "prompt_tokens": 0, "completion_tokens": 0, "embed_tokens": 0, "tool_traces": []}
    _request.set(ctx)
    return ctx

def current() -> dict[str, Any] | None:
    return _request.get()

def add_usage(*, prompt_tokens: int = 0, completion_tokens: int = 0, embed_tokens: int = 0) -> None:
    ctx = _request.get()
    if ctx is None:
        return
    ctx["prompt_tokens"] += int(prompt_tokens or 0)
    ctx["completion_tokens"] += int(completion_tokens or 0)
    ctx["embed_tokens"] += int(embed_tokens or 0)

def add_tool_traces(traces: list[Any]) -> None:
    ctx = _request.get()
    if ctx is None:
        return
    for t in traces:
        if hasattr(t, "__dict__"):
            row = {k: getattr(t, k) for k in ("tool", "args", "ok", "status_code", "issue_keys", "error") if hasattr(t, k)}
        elif isinstance(t, dict):
            row = {k: t.get(k) for k in ("tool", "args", "ok", "status_code", "issue_keys", "error")}
        else:
            continue
        ctx["tool_traces"].append(row)

def estimate_cost(prompt_tokens: int, completion_tokens: int, embed_tokens: int) -> float:
    return round(
        prompt_tokens / 1_000_000 * PRICE["chat_in"]
        + completion_tokens / 1_000_000 * PRICE["chat_out"]
        + embed_tokens / 1_000_000 * PRICE["embed"],
        6,
    )

def finish_request(ctx: dict[str, Any], status: int, user_id: str | None, project: str | None) -> dict[str, Any]:
    ms = round(1000 * (time.perf_counter() - ctx["started"]), 1)
    rec = {
        "request_id": ctx["request_id"], "method": ctx["method"], "path": ctx["path"],
        "status": status, "latency_ms": ms, "user_id": user_id, "project": project,
        "prompt_tokens": ctx["prompt_tokens"], "completion_tokens": ctx["completion_tokens"],
        "embed_tokens": ctx["embed_tokens"],
        "estimated_cost_usd": estimate_cost(ctx["prompt_tokens"], ctx["completion_tokens"], ctx["embed_tokens"]),
        "tool_traces": list(ctx["tool_traces"]),
    }
    with _lock:
        _events.append(rec)
    _request.set(None)
    return rec

def snapshot() -> dict[str, Any]:
    with _lock:
        rows = list(_events)
    lat = [r["latency_ms"] for r in rows]
    return {
        "requests": len(rows),
        "latency_ms_avg": round(sum(lat) / len(lat), 1) if lat else 0.0,
        "latency_ms_max": max(lat) if lat else 0.0,
        "prompt_tokens": sum(r["prompt_tokens"] for r in rows),
        "completion_tokens": sum(r["completion_tokens"] for r in rows),
        "embed_tokens": sum(r["embed_tokens"] for r in rows),
        "estimated_cost_usd": round(sum(r["estimated_cost_usd"] for r in rows), 6),
        "recent": rows[-20:],
    }

def reset() -> None:
    with _lock:
        _events.clear()
    _request.set(None)

def record_openai_usage(resp: Any, *, embed: bool = False) -> None:
    usage = getattr(resp, "usage", None)
    if usage is None:
        return
    prompt = int(getattr(usage, "prompt_tokens", 0) or getattr(usage, "input_tokens", 0) or 0)
    completion = int(getattr(usage, "completion_tokens", 0) or getattr(usage, "output_tokens", 0) or 0)
    total = int(getattr(usage, "total_tokens", 0) or 0)
    if embed:
        add_usage(embed_tokens=total or prompt)
    else:
        add_usage(prompt_tokens=prompt, completion_tokens=completion)
