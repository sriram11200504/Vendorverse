"""Central configuration. All secrets come from environment variables (.env supported)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent

# .env in backend/ wins over repo root .env; real env vars win over both.
load_dotenv(REPO_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env", override=True)

# python.org builds of Python on macOS ship without root CAs; use certifi's bundle (verification stays ON).
if not os.getenv("SSL_CERT_FILE"):
    try:
        import certifi

        os.environ["SSL_CERT_FILE"] = certifi.where()
    except ImportError:
        pass


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # Storage
    database_path: Path = Path(os.getenv("DATABASE_PATH", str(BACKEND_DIR / "var" / "vendorsense.db")))
    upload_dir: Path = Path(os.getenv("UPLOAD_DIR", str(BACKEND_DIR / "var" / "uploads")))
    sample_dir: Path = REPO_DIR / "data" / "invoices"
    seed_path: Path = REPO_DIR / "data" / "seed.json"
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "10"))

    # Company (single-tenant MVP)
    company_name: str = os.getenv("COMPANY_NAME", "Deccan Precision Components Pvt. Ltd.")

    # Memory
    memory_backend: str = os.getenv("MEMORY_BACKEND", "auto").lower()  # auto | hindsight | local | disabled
    hindsight_api_key: str | None = os.getenv("HINDSIGHT_API_KEY") or None
    hindsight_base_url: str = os.getenv("HINDSIGHT_BASE_URL", "https://api.hindsight.ai")
    hindsight_bank_id: str = os.getenv("HINDSIGHT_BANK_ID", "deccan-precision-ap")
    hindsight_timeout: float = float(os.getenv("HINDSIGHT_TIMEOUT", "60"))

    # LLM (Groq, OpenAI-compatible endpoint)
    groq_api_key: str | None = os.getenv("GROQ_API_KEY") or None
    groq_base_url: str = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
    groq_model: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    groq_fallback_model: str = os.getenv("GROQ_FALLBACK_MODEL", "openai/gpt-oss-20b")
    llm_timeout: float = float(os.getenv("LLM_TIMEOUT", "45"))

    # API
    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]
    )
    allow_reset: bool = _bool("ALLOW_RESET", True)

    @property
    def resolved_memory_backend(self) -> str:
        if self.memory_backend == "auto":
            return "hindsight" if self.hindsight_api_key else "local"
        return self.memory_backend


settings = Settings()
