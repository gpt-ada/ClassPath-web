"""Shared LLM and embedding client.

Every model call in the app goes through here, so switching from local Ollama
to a hosted OpenAI-compatible API (Groq, OpenAI, Together, ...) is a settings
change, not a code change. See app/config.py for the variables.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Callable

import requests

from app.config import Settings, get_settings

log = logging.getLogger(__name__)

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)


class LLMError(RuntimeError):
    """The model service could not be reached or returned something unusable."""


def _strip_thinking(text: str) -> str:
    text = THINK_BLOCK.sub("", text)
    if "</think>" in text:  # Unclosed opening tag was cut off.
        text = text.split("</think>", 1)[1]
    return text.strip()


class LLMClient:
    def __init__(self, settings: Settings | None = None, *, post: Callable = requests.post,
                 timeout: float = 120):
        self.settings = settings or get_settings()
        self.post = post
        self.timeout = timeout

    # -- HTTP ---------------------------------------------------------------

    def _call(self, url: str, payload: dict, api_key: str) -> dict:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        try:
            response = self.post(url, json=payload, headers=headers, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except requests.Timeout:
            raise LLMError("The language model timed out.") from None
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else "?"
            if status == 429:
                raise LLMError("The language model is rate limited. Try again in a minute.") from None
            raise LLMError(f"The language model returned HTTP {status}.") from None
        except (requests.RequestException, ValueError):
            raise LLMError("Could not reach the language model service.") from None

    # -- Chat -----------------------------------------------------------------

    def chat(self, system: str, user: str, *, schema: dict | None = None,
             temperature: float = 0) -> str:
        """Return the assistant's text. With a schema, ask for JSON only."""
        s = self.settings
        if s.llm_provider == "ollama":
            payload = {
                "model": s.llm_model,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}],
                "stream": False,
                "think": False,
                "options": {"temperature": temperature, "num_ctx": 8192},
            }
            if schema is not None:
                payload["format"] = schema
            data = self._call(s.llm_base_url + "/api/chat", payload, s.llm_api_key)
            try:
                content = data["message"]["content"]
            except (KeyError, TypeError):
                raise LLMError("Unexpected response from Ollama.") from None
            if "total_duration" in data:
                log.info("ollama %s: %.2fs, %s in / %s out tokens", data.get("model"),
                         data["total_duration"] / 1e9, data.get("prompt_eval_count"),
                         data.get("eval_count"))
        else:
            if schema is not None:
                # json_object mode is the most widely supported structured mode;
                # the schema itself goes in the prompt.
                system = (system + "\n\nReturn a JSON object that matches this JSON Schema:\n"
                          + json.dumps(schema))
            payload = {
                "model": s.llm_model,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}],
                "temperature": temperature,
            }
            if schema is not None:
                payload["response_format"] = {"type": "json_object"}
            data = self._call(s.llm_base_url + "/chat/completions", payload, s.llm_api_key)
            try:
                content = data["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError):
                raise LLMError("Unexpected response from the language model API.") from None
            usage = data.get("usage") or {}
            log.info("%s: %s in / %s out tokens", s.llm_model,
                     usage.get("prompt_tokens"), usage.get("completion_tokens"))
        if not isinstance(content, str):
            raise LLMError("The language model returned no text.")
        return _strip_thinking(content)

    def chat_json(self, system: str, user: str, schema: dict) -> dict:
        text = self.chat(system, user, schema=schema)
        # Some hosted models wrap JSON in a ```json fence despite instructions.
        fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
        if fenced:
            text = fenced.group(1)
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            raise LLMError("The language model did not return valid JSON.") from None
        if not isinstance(data, dict):
            raise LLMError("The language model returned JSON that is not an object.")
        return data

    # -- Embeddings -----------------------------------------------------------

    def embed(self, texts: list[str], *, model: str | None = None) -> list[list[float]]:
        s = self.settings
        model = model or s.embed_model
        if s.embed_provider == "ollama":
            data = self._call(s.embed_base_url + "/api/embed", {"model": model, "input": texts},
                              s.embed_api_key)
            vectors = data.get("embeddings") if isinstance(data, dict) else None
        else:
            data = self._call(s.embed_base_url + "/embeddings", {"model": model, "input": texts},
                              s.embed_api_key)
            rows = data.get("data") if isinstance(data, dict) else None
            vectors = ([row.get("embedding") for row in sorted(rows, key=lambda r: r.get("index", 0))]
                       if isinstance(rows, list) else None)
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise LLMError("The embedding service returned the wrong number of vectors.")
        return vectors


def get_client() -> LLMClient:
    return LLMClient()
