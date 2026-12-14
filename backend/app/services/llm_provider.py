"""Configurable LLM inference service supporting Groq, local Ollama, and transparent fallback."""

from __future__ import annotations

import asyncio
import contextlib
import time
from dataclasses import dataclass

import httpx
from groq import AsyncGroq

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.redaction import redact_secrets

logger = get_logger("llm_provider")
_OLLAMA_BACKOFF_UNTIL: dict[str, float] = {}
_GROQ_SEMAPHORES: dict[int, asyncio.Semaphore] = {}


def _get_groq_semaphore() -> asyncio.Semaphore:
    loop_id = id(asyncio.get_running_loop())
    sem = _GROQ_SEMAPHORES.get(loop_id)
    if sem is None:
        sem = asyncio.Semaphore(1)
        _GROQ_SEMAPHORES[loop_id] = sem
    return sem


@dataclass
class LLMGenerationResult:
    content: str | None
    provider_used: str
    model_used: str | None
    used_live_llm: bool
    notice: str | None = None


class LLMProvider:
    """Unified async LLM abstraction with provider fallback, timeouts, and secret redaction."""

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        preferred_provider: str = "auto",
        preferred_model: str | None = None,
        temperature: float = 0.15,
        max_tokens: int = 1600,
        timeout_seconds: float | None = None,
    ) -> LLMGenerationResult:
        settings = get_settings()
        timeout = timeout_seconds or float(settings.agent_timeout_seconds)

        # Always redact accidental secrets before sending prompts externally or locally
        safe_system = redact_secrets(system_prompt)
        safe_user = redact_secrets(user_prompt)

        groq_key = settings.groq_api_key.strip()
        groq_model = (preferred_model or "").strip() or settings.effective_groq_model
        ollama_model = (preferred_model or "").strip() or settings.ollama_model

        providers_to_try = []
        if preferred_provider == "groq":
            providers_to_try = ["groq", "ollama"]
        elif preferred_provider == "ollama":
            providers_to_try = ["ollama"]
        else:
            if groq_key:
                providers_to_try.append("groq")
            providers_to_try.append("ollama")

        last_error: str | None = None

        for provider in providers_to_try:
            if provider == "groq":
                if not groq_key:
                    last_error = "GROQ_API_KEY is not configured."
                    continue
                res = await self._call_groq(
                    api_key=groq_key,
                    model=groq_model,
                    system_prompt=safe_system,
                    user_prompt=safe_user,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    timeout=timeout,
                )
                if res.used_live_llm:
                    return res
                last_error = res.notice

            elif provider == "ollama":
                res = await self._call_ollama(
                    base_url=settings.ollama_base_url,
                    model=ollama_model,
                    system_prompt=safe_system,
                    user_prompt=safe_user,
                    temperature=temperature,
                    timeout=min(timeout, 25.0),
                )
                if res.used_live_llm:
                    return res
                last_error = res.notice

        return LLMGenerationResult(
            content=None,
            provider_used="deterministic_only",
            model_used=None,
            used_live_llm=False,
            notice=last_error
            or "No live LLM provider is configured. Set GROQ_API_KEY in .env or run Ollama locally for LLM synthesis.",
        )

    async def _call_groq(
        self,
        *,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        timeout: float,
    ) -> LLMGenerationResult:
        sem = _get_groq_semaphore()
        async with sem:
            for attempt in range(4):
                try:
                    client = AsyncGroq(api_key=api_key, timeout=timeout)
                    completion = await client.chat.completions.create(
                        model=model,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        temperature=temperature,
                        max_tokens=max_tokens,
                    )
                    text = (completion.choices[0].message.content or "").strip()
                    if text:
                        await asyncio.sleep(1.8)
                        return LLMGenerationResult(
                            content=redact_secrets(text, [api_key]),
                            provider_used="groq",
                            model_used=model,
                            used_live_llm=True,
                        )
                except Exception as exc:  # noqa: BLE001 - isolate provider SDK errors to fall back cleanly
                    logger.warning(
                        "Groq inference attempt=%d failed (%s)", attempt + 1, type(exc).__name__
                    )
                    if attempt < 3:
                        if type(exc).__name__ == "RateLimitError":
                            delay = min(35.0, 10.0 * (attempt + 1))
                            resp = getattr(exc, "response", None)
                            hdrs = getattr(resp, "headers", None) if resp is not None else None
                            if hdrs and "retry-after" in hdrs:
                                with contextlib.suppress(ValueError):
                                    delay = min(35.0, max(2.0, float(hdrs["retry-after"]) + 1.0))
                            await asyncio.sleep(delay)
                        else:
                            await asyncio.sleep(1.0)
        return LLMGenerationResult(
            content=None,
            provider_used="deterministic_only",
            model_used=None,
            used_live_llm=False,
            notice="Groq inference could not be reached or failed.",
        )

    async def _call_ollama(
        self,
        *,
        base_url: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        timeout: float,
    ) -> LLMGenerationResult:
        endpoint = f"{base_url.rstrip('/')}/api/chat"
        now = time.monotonic()
        if _OLLAMA_BACKOFF_UNTIL.get(base_url, 0.0) > now:
            return LLMGenerationResult(
                content=None,
                provider_used="deterministic_only",
                model_used=None,
                used_live_llm=False,
                notice="Neither Groq API key nor local Ollama is available.",
            )
        payload = {
            "model": model,
            "stream": False,
            "options": {"temperature": temperature},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=0.5)) as client:
                resp = await client.post(endpoint, json=payload)
            if resp.status_code == 200:
                _OLLAMA_BACKOFF_UNTIL.pop(base_url, None)
                data = resp.json()
                text = ((data.get("message") or {}).get("content") or "").strip()
                if text:
                    return LLMGenerationResult(
                        content=redact_secrets(text),
                        provider_used="ollama",
                        model_used=model,
                        used_live_llm=True,
                    )
        except (httpx.HTTPError, OSError, RuntimeError, ValueError, TimeoutError) as exc:
            _OLLAMA_BACKOFF_UNTIL[base_url] = time.monotonic() + 10.0
            logger.info("Ollama local inference unavailable (%s)", type(exc).__name__)
        return LLMGenerationResult(
            content=None,
            provider_used="deterministic_only",
            model_used=None,
            used_live_llm=False,
            notice="Neither Groq API key nor local Ollama is available.",
        )
