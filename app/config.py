"""One place for every setting ClassPath reads from the environment.

Values come from real environment variables first, then from a `.env` file in
the repository root (see `.env.example`). Nothing here talks to the network.

Supabase:
    SUPABASE_URL / SUPABASE_KEY        preferred names
    CLASSPATH_SUPABASE_URL / _KEY      older names, still accepted

LLM (constraint extraction and RAG answers):
    LLM_PROVIDER   "ollama" (default, local) or "openai" (any OpenAI-compatible
                   API, e.g. Groq)
    LLM_BASE_URL   default http://localhost:11434 for ollama
    LLM_MODEL      default qwen3:4b
    LLM_API_KEY    needed for hosted providers
    (OLLAMA_URL / OLLAMA_MODEL are still accepted for the ollama provider.)

Embeddings (semantic course search):
    EMBED_PROVIDER, EMBED_BASE_URL, EMBED_MODEL, EMBED_API_KEY
    Default to the same provider/URL as the LLM and nomic-embed-text.

Web API:
    CORS_ORIGINS        comma-separated, default http://localhost:5173,http://localhost:3000
    MAX_MESSAGE_CHARS   default 2000
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import os
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"

PROVIDERS = {"ollama", "openai"}


def read_env_file(path: Path | None) -> dict[str, str]:
    """Parse simple KEY=value lines. Missing file -> empty dict."""
    values: dict[str, str] = {}
    if path is None or not Path(path).exists():
        return values
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.removeprefix("export ").partition("=")
        if sep:
            values[key.strip()] = value.strip().strip("\"'")
    return values


def validate_service_url(url: str, name: str) -> str:
    """Require https, except plain http on localhost for local development."""
    parsed = urlparse(url)
    local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if not parsed.hostname or parsed.scheme not in ({"https", "http"} if local else {"https"}):
        raise ValueError(f"{name} must be an https URL (http is allowed only for localhost).")
    return url.rstrip("/")


@dataclass(frozen=True)
class Settings:
    supabase_url: str = ""
    supabase_key: str = field(default="", repr=False)

    llm_provider: str = "ollama"
    llm_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:4b"
    llm_api_key: str = field(default="", repr=False)

    embed_provider: str = "ollama"
    embed_base_url: str = "http://localhost:11434"
    embed_model: str = "nomic-embed-text"
    embed_api_key: str = field(default="", repr=False)

    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://localhost:3000")
    max_message_chars: int = 2000

    def __post_init__(self):
        for name in ("llm_provider", "embed_provider"):
            if getattr(self, name) not in PROVIDERS:
                raise ValueError(f"{name.upper()} must be one of: {', '.join(sorted(PROVIDERS))}")
        if self.max_message_chars < 1:
            raise ValueError("MAX_MESSAGE_CHARS must be positive.")

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_key)

    @classmethod
    def from_env(cls, env_file: Path | None = ENV_FILE, environ=None) -> "Settings":
        values = read_env_file(env_file)
        values.update(os.environ if environ is None else environ)
        get = lambda *names, default="": next(
            (values[n].strip() for n in names if values.get(n, "").strip()), default)

        supabase_url = get("SUPABASE_URL", "CLASSPATH_SUPABASE_URL")
        if supabase_url:
            supabase_url = validate_service_url(supabase_url, "SUPABASE_URL")

        llm_provider = get("LLM_PROVIDER", default="ollama").lower()
        # OLLAMA_URL historically pointed at .../api/chat; keep only the base.
        ollama_base = get("OLLAMA_URL", default="").split("/api/")[0]
        llm_base_url = get("LLM_BASE_URL", default=ollama_base if llm_provider == "ollama" and ollama_base
                           else "http://localhost:11434")
        llm_model = get("LLM_MODEL", *(("OLLAMA_MODEL",) if llm_provider == "ollama" else ()),
                        default="qwen3:4b")
        llm_api_key = get("LLM_API_KEY")

        embed_provider = get("EMBED_PROVIDER", default=llm_provider).lower()
        same = embed_provider == llm_provider
        embed_base_url = get("EMBED_BASE_URL", default=llm_base_url if same else "http://localhost:11434")
        embed_api_key = get("EMBED_API_KEY", default=llm_api_key if same else "")

        origins = tuple(o.strip().rstrip("/") for o in get(
            "CORS_ORIGINS", default="http://localhost:5173,http://localhost:3000").split(",") if o.strip())

        try:
            max_chars = int(get("MAX_MESSAGE_CHARS", default="2000"))
        except ValueError:
            raise ValueError("MAX_MESSAGE_CHARS must be an integer.") from None

        return cls(
            supabase_url=supabase_url,
            supabase_key=get("SUPABASE_KEY", "CLASSPATH_SUPABASE_KEY"),
            llm_provider=llm_provider,
            llm_base_url=validate_service_url(llm_base_url, "LLM_BASE_URL"),
            llm_model=llm_model,
            llm_api_key=llm_api_key,
            embed_provider=embed_provider,
            embed_base_url=validate_service_url(embed_base_url, "EMBED_BASE_URL"),
            embed_model=get("EMBED_MODEL", default="nomic-embed-text"),
            embed_api_key=embed_api_key,
            cors_origins=origins,
            max_message_chars=max_chars,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()


def export_supabase_env(settings: Settings) -> None:
    """The older loaders (course_source, rag.course_loader) read SUPABASE_URL and
    SUPABASE_KEY directly. Fill those in once at startup instead of per request."""
    if settings.supabase_configured:
        os.environ.setdefault("SUPABASE_URL", settings.supabase_url)
        os.environ.setdefault("SUPABASE_KEY", settings.supabase_key)
