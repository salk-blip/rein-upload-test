import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def load_local_config():
    path = ROOT / ".env"
    if not path.is_file():
        return
    for key, value in dotenv_values(path, encoding="utf-8-sig").items():
        if value is not None:
            os.environ.setdefault(key, value)


load_local_config()


def settings():
    source = os.getenv("LLM_ENV_FILE", "").strip()
    provider = dotenv_values(ROOT / Path(source).expanduser(), encoding="utf-8-sig") if source else {}
    return {
        "model_url": os.getenv("LLM_BASE_URL", provider.get("LLM_BASE_URL") or "").strip().rstrip("/"),
        "model": os.getenv("LLM_MODEL", provider.get("LLM_MODEL") or "").strip(),
        "model_key": os.getenv("LLM_API_KEY", provider.get("LLM_API_KEY") or "").strip(),
        "judge_url": os.getenv("JUDGE0_BASE_URL", "").strip().rstrip("/"),
        "judge_token": os.getenv("JUDGE0_TOKEN", "").strip(),
        "judge_language": os.getenv("JUDGE0_LANGUAGE_ID", "71").strip(),
    }
