"""Settings parsing and the shared LLM client, with no network."""

import json

import pytest
import requests

from app.config import Settings
from app.llm.client import LLMClient, LLMError
from app.rl_live_catalog import ClassPathConfig


def settings(**env):
    return Settings.from_env(env_file=None, environ=env)


def test_defaults_are_local_ollama():
    s = settings()
    assert s.llm_provider == "ollama"
    assert s.llm_base_url == "http://localhost:11434"
    assert s.llm_model == "qwen3:4b"
    assert s.embed_model == "nomic-embed-text"
    assert not s.supabase_configured


def test_any_supabase_project_is_accepted():
    s = settings(SUPABASE_URL="https://myproject.supabase.co/", SUPABASE_KEY="k")
    config = ClassPathConfig.from_settings(s)
    assert config.url == "https://myproject.supabase.co"
    assert config.project == "myproject"


def test_old_variable_names_still_work():
    s = settings(CLASSPATH_SUPABASE_URL="https://old.supabase.co", CLASSPATH_SUPABASE_KEY="k",
                 OLLAMA_URL="http://localhost:11434/api/chat", OLLAMA_MODEL="qwen3:8b")
    assert s.supabase_url == "https://old.supabase.co"
    assert s.llm_base_url == "http://localhost:11434"
    assert s.llm_model == "qwen3:8b"


def test_plain_http_only_for_localhost():
    with pytest.raises(ValueError):
        settings(SUPABASE_URL="http://example.com")
    assert settings(SUPABASE_URL="http://localhost:54321").supabase_url == "http://localhost:54321"


def test_missing_supabase_settings_are_reported():
    with pytest.raises(ValueError, match="SUPABASE_URL"):
        ClassPathConfig.from_settings(settings())


def test_unknown_provider_is_rejected():
    with pytest.raises(ValueError):
        settings(LLM_PROVIDER="mystery")


def test_cors_origins_are_split():
    s = settings(CORS_ORIGINS="https://a.dev/, https://b.dev")
    assert s.cors_origins == ("https://a.dev", "https://b.dev")


class FakeResponse:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def raise_for_status(self):
        if self.status_code >= 400:
            error = requests.HTTPError()
            error.response = self
            raise error

    def json(self):
        return self.body


def recording(body, status=200):
    calls = []

    def post(url, json, headers, timeout):
        calls.append({"url": url, "json": json, "headers": headers})
        return FakeResponse(body, status)
    return post, calls


SCHEMA = {"type": "object", "properties": {"term": {"type": "string"}}}


def test_ollama_chat_json_sends_schema_as_format():
    post, calls = recording({"message": {"content": '{"term": "2026-fall"}'}})
    client = LLMClient(settings(), post=post)
    assert client.chat_json("sys", "user", SCHEMA) == {"term": "2026-fall"}
    assert calls[0]["url"] == "http://localhost:11434/api/chat"
    assert calls[0]["json"]["format"] == SCHEMA
    assert "Authorization" not in calls[0]["headers"]


def test_openai_compatible_chat_json_strips_think_and_fences():
    content = '<think>hmm</think>```json\n{"term": "2027-spring"}\n```'
    post, calls = recording({"choices": [{"message": {"content": content}}]})
    s = settings(LLM_PROVIDER="openai", LLM_BASE_URL="https://api.groq.com/openai/v1",
                 LLM_MODEL="qwen/qwen3-32b", LLM_API_KEY="secret")
    data = LLMClient(s, post=post).chat_json("sys", "user", SCHEMA)
    assert data == {"term": "2027-spring"}
    sent = calls[0]
    assert sent["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert sent["headers"]["Authorization"] == "Bearer secret"
    assert sent["json"]["response_format"] == {"type": "json_object"}
    assert json.dumps(SCHEMA) in sent["json"]["messages"][0]["content"]


def test_rate_limit_becomes_friendly_error():
    post, _ = recording({}, status=429)
    with pytest.raises(LLMError, match="rate limited"):
        LLMClient(settings(), post=post).chat("sys", "user")


def test_invalid_json_is_an_llm_error():
    post, _ = recording({"message": {"content": "not json"}})
    with pytest.raises(LLMError):
        LLMClient(settings(), post=post).chat_json("sys", "user", SCHEMA)


def test_embeddings_for_both_providers():
    post, calls = recording({"embeddings": [[0.1, 0.2]]})
    assert LLMClient(settings(), post=post).embed(["x"]) == [[0.1, 0.2]]
    assert calls[0]["url"].endswith("/api/embed")

    post, calls = recording({"data": [{"index": 1, "embedding": [2.0]},
                                      {"index": 0, "embedding": [1.0]}]})
    s = settings(EMBED_PROVIDER="openai", EMBED_BASE_URL="https://api.example.com/v1")
    assert LLMClient(s, post=post).embed(["a", "b"]) == [[1.0], [2.0]]
    assert calls[0]["url"] == "https://api.example.com/v1/embeddings"


def test_wrong_number_of_embeddings_is_an_error():
    post, _ = recording({"embeddings": []})
    with pytest.raises(LLMError):
        LLMClient(settings(), post=post).embed(["x"])
