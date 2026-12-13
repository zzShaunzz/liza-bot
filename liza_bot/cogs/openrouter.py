"""One place for AI requests, used by Liza, the zombie game and the murder mystery.

Free models change often. If one is rejected, the next is tried. To change the
list, edit BACKUP_MODELS, or set MODEL to put your own choice first.
"""
import asyncio
import logging
import os
import random

import httpx

log = logging.getLogger("openrouter")

URL = "https://openrouter.ai/api/v1/chat/completions"
BACKUP_MODELS = [
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "openrouter/free",          # OpenRouter picks whichever free model is available
]
BAD_KEY = (401, 402, 403)       # problem with the key: try another one


class AIError(Exception):
    def __init__(self, status=None, detail="no response"):
        super().__init__(f"{status or 'error'}: {detail}")
        self.status = status
        self.tried = []          # what each attempt said, for !testliza


def api_keys():
    return [k for i in range(1, 8) if (k := os.getenv(f"OPENROUTER_API_KEY_{i}"))]


def models():
    return list(dict.fromkeys(m for m in [os.getenv("MODEL"), *BACKUP_MODELS] if m))


async def _attempts(messages, timeout, params):
    keys = api_keys()
    if not keys:
        raise AIError(detail="no API keys set")
    error = AIError()
    tried = []
    async with httpx.AsyncClient(timeout=timeout) as http:
        for key in random.sample(keys, len(keys))[:3]:
            for model in models():
                try:
                    reply = await http.post(
                        URL,
                        headers={"Authorization": f"Bearer {key}", "X-Title": "Liza Bot"},
                        json={"model": model, "messages": messages, **params},
                    )
                    if reply.status_code != 200:
                        error = AIError(reply.status_code, reply.text[:300])
                        log.warning("%s rejected the request: %s", model, error)
                        tried.append(f"{model} -> {reply.status_code}: {reply.text[:150]}")
                        if reply.status_code in BAD_KEY:
                            break
                        continue
                    text = (reply.json()["choices"][0]["message"]["content"] or "").strip()
                    if text:
                        return text
                    error = AIError(detail=f"{model} returned an empty reply")
                except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as e:
                    error = AIError(detail=f"{type(e).__name__} from {model}")
                log.warning("%s", error)
                tried.append(str(error)[:150])
    error.tried = list(dict.fromkeys(tried))
    raise error


async def chat(messages, timeout=30.0, deadline=60.0, **params):
    """Return the reply text, or raise AIError."""
    try:
        return await asyncio.wait_for(_attempts(messages, timeout, params), deadline)
    except asyncio.TimeoutError:
        raise AIError(detail="timed out") from None
