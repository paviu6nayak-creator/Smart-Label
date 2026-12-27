import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
DATASETS_DIR = BASE_DIR / "datasets"
REPORTS_DIR = BASE_DIR / "reports"
LLM_CACHE_DIR = DATA_DIR / "llm_cache"

APP_NAME = "Smart Product Verification System API"
APP_VERSION = "0.1.0"


def _load_dotenv(env_path: Path) -> None:
    """Load key=value pairs from .env into os.environ without overwriting existing env vars."""
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


_load_dotenv(BASE_DIR / ".env")

LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "none").strip().lower() or "none"
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b").strip()

CORS_ORIGINS: list[str] = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]
MAX_UPLOAD_BYTES: int = int(float(os.getenv("MAX_UPLOAD_MB", "10")) * 1024 * 1024)
RATE_LIMIT_PER_MINUTE: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "30"))
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
