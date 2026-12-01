"""OpenRouter client with retry/backoff and usage accounting."""
from __future__ import annotations

import asyncio
import os
import random
import time
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

API_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "baidu/ernie-5.5-flash-preview:free"

# Paid-parity reference price (GPT-4o-mini list). Used only to estimate what a
# run would cost on a paid model; the free tier itself reports cost 0.
PARITY_IN_PER_M = 0.15
PARITY_OUT_PER_M = 0.60


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self, model: str | None = None, api_key: str | None = None, timeout: float = 120.0):
        self.model = model or os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL)
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY", "")
        self.timeout = timeout
        if not self.api_key:
            raise LLMError("OPENROUTER_API_KEY is not set")

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        json_mode: bool = False,
        max_tokens: int = 1500,
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/prior-auth-extractor",
            "X-Title": "prior-auth-extractor",
        }

        delay = 2.0
        last = ""
        for attempt in range(6):
            started = time.perf_counter()
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    r = await client.post(API_URL, json=payload, headers=headers)
            except httpx.HTTPError as e:  # network
                last = f"network: {e}"
                if attempt < 5:
                    await asyncio.sleep(delay + random.uniform(0, 0.5))
                    delay = min(delay * 2, 30)
                    continue
                raise LLMError(last) from e

            latency_ms = int((time.perf_counter() - started) * 1000)

            if r.status_code in (429, 500, 502, 503, 504) and attempt < 5:
                retry_after = r.headers.get("retry-after")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else delay
                await asyncio.sleep(wait + random.uniform(0, 0.5))
                delay = min(delay * 2, 30)
                continue
            if r.status_code >= 400:
                raise LLMError(f"HTTP {r.status_code}: {r.text[:300]}")

            data = r.json()
            if data.get("error"):
                raise LLMError(str(data["error"])[:300])

            choice = (data.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            usage = data.get("usage") or {}
            return {
                "content": msg.get("content") or "",
                "tool_calls": msg.get("tool_calls") or [],
                "usage": {
                    "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                    "completion_tokens": int(usage.get("completion_tokens") or 0),
                    "cost_usd": float(usage.get("cost") or 0.0),
                },
                "latency_ms": latency_ms,
                "finish_reason": choice.get("finish_reason"),
            }

        raise LLMError(f"retries exhausted: {last}")


def parity_cost(usage: dict[str, int]) -> float:
    return (
        usage["prompt_tokens"] / 1_000_000 * PARITY_IN_PER_M
        + usage["completion_tokens"] / 1_000_000 * PARITY_OUT_PER_M
    )