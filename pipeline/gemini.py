"""Gemini JSON generation with streaming, bounded retries and optional fallback models.

Models come from the GEMINI_MODELS env var (comma separated, tried in order).
Default is gemini-3.8-flash only. A model that answers 404 is dropped for the
rest of the run, and so is one whose quota is exhausted (429 "quota");
other 429/5xx/timeouts are retried with backoff inside TOTAL_BUDGET.
"""

import json
import os
import re
import time

import requests

from .common import log

DEFAULT_MODELS = "gemini-3.8-flash"
BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"

MAX_ATTEMPTS = 5
BACKOFF = [5, 15, 30, 45]       # seconds between rounds
CONNECT_TIMEOUT = 15
CHUNK_TIMEOUT = 90               # max silence between streamed chunks
TOTAL_BUDGET = 8 * 60            # hard cap for the whole call
RETRYABLE = {408, 429, 500, 502, 503, 504}


class GeminiError(RuntimeError):
    pass


def models_from_env() -> list[str]:
    raw = os.environ.get("GEMINI_MODELS", "").strip() or DEFAULT_MODELS
    return [m.strip() for m in raw.split(",") if m.strip()]


def _error_detail(text: str) -> str:
    """Short error text; for quota errors include which limit was hit and the retry delay."""
    try:
        err = json.loads(text).get("error", {})
    except (ValueError, AttributeError):
        return text[:300].replace("\n", " ")
    msg = str(err.get("message", "")).split("\n")[0][:200]
    extra = []
    for d in err.get("details") or []:
        for v in d.get("violations") or []:
            if v.get("quotaId"):
                extra.append(f"limit={v['quotaId']} value={v.get('quotaValue', '?')}")
        if d.get("retryDelay"):
            extra.append(f"retryDelay={d['retryDelay']}")
    return f"{err.get('status', '')} {msg}" + (f" [{'; '.join(extra)}]" if extra else "")


def _stream(model: str, api_key: str, body: dict) -> str:
    resp = requests.post(
        BASE_URL.format(model=model),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        stream=True,
        timeout=(CONNECT_TIMEOUT, CHUNK_TIMEOUT),
    )
    with resp:
        if resp.status_code != 200:
            detail = _error_detail(resp.text)
            err = GeminiError(f"HTTP {resp.status_code}: {detail}")
            err.status = resp.status_code
            raise err
        pieces, finish = [], None
        for raw in resp.iter_lines():
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if not data or data == "[DONE]":
                continue
            chunk = json.loads(data)
            if "error" in chunk:
                raise GeminiError(f"stream error: {json.dumps(chunk['error'])[:300]}")
            for cand in chunk.get("candidates") or []:
                for part in (cand.get("content") or {}).get("parts") or []:
                    if part.get("text") and not part.get("thought"):
                        pieces.append(part["text"])
                finish = cand.get("finishReason") or finish
    text = "".join(pieces).strip()
    if not text:
        raise GeminiError(f"empty response (finishReason={finish})")
    if finish not in (None, "STOP"):
        log(f"[{model}] warning: finishReason={finish}")
    return text


def _parse_json(text: str) -> dict:
    text = text.strip()
    m = re.match(r"^```[\w-]*\s*\n?(.*?)\n?```\s*$", text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    if not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start:end + 1]
    return json.loads(text)


def generate_json(prompt: str, temperature: float = 0.8) -> dict:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise GeminiError("GEMINI_API_KEY is not set")
    models = models_from_env()
    base_cfg = {"temperature": temperature, "responseMimeType": "application/json"}
    # Low thinking = faster first token; includeThoughts keeps the stream alive while the
    # model thinks (thought parts are skipped). Dropped per model if the API rejects it.
    thinking_ok = {m: True for m in models}

    def body_for(model: str) -> dict:
        cfg = dict(base_cfg)
        if thinking_ok.get(model, False):
            cfg["thinkingConfig"] = {"thinkingLevel": "low", "includeThoughts": True}
        return {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": cfg}

    started = time.monotonic()
    last = "no attempt made"
    for attempt in range(1, MAX_ATTEMPTS + 1):
        for model in list(models):
            log(f"[{model}] attempt {attempt}/{MAX_ATTEMPTS}")
            try:
                try:
                    return _parse_json(_stream(model, api_key, body_for(model)))
                except GeminiError as e:
                    if getattr(e, "status", None) == 400 and thinking_ok.get(model) and "thinking" in str(e).lower():
                        log(f"[{model}] thinkingConfig not accepted - retrying without it")
                        thinking_ok[model] = False
                        return _parse_json(_stream(model, api_key, body_for(model)))
                    raise
            except GeminiError as e:
                last = f"{model}: {e}"
                status = getattr(e, "status", None)
                if status == 404:
                    log(f"[{model}] not found (404) - dropping it")
                    models.remove(model)
                elif status == 429 and "quota" in str(e).lower():
                    log(f"[{model}] quota exhausted (429) - dropping it; check limits at aistudio.google.com")
                    models.remove(model)
                elif status is not None and status not in RETRYABLE:
                    raise GeminiError(f"non-retryable: {last}") from e
                else:
                    log(f"[{model}] failed: {e}")
            except json.JSONDecodeError as e:
                last = f"{model}: invalid JSON ({e})"
                log(f"[{model}] returned invalid JSON: {e}")
            except requests.RequestException as e:
                last = f"{model}: network error ({e})"
                log(f"[{model}] network error: {e}")

        if not models:
            raise GeminiError(f"no usable model left (last: {last})")
        if attempt == MAX_ATTEMPTS:
            break
        delay = BACKOFF[min(attempt - 1, len(BACKOFF) - 1)]
        elapsed = time.monotonic() - started
        if elapsed + delay > TOTAL_BUDGET:
            log(f"time budget used up after {elapsed:.0f}s")
            break
        log(f"waiting {delay}s before next round (elapsed {elapsed:.0f}s)")
        time.sleep(delay)

    raise GeminiError(f"gave up after {attempt} round(s); last error: {last}")
