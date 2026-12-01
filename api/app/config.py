"""Configuration. Secrets come only from the local, git-ignored api/.env file."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


class Config:
    TESTING = False
    DB_PATH = os.environ.get("DB_PATH", str(ROOT / "data" / "maa.sqlite"))
    JWT_SECRET = os.environ.get("JWT_SECRET", "")
    JWT_TTL_SECONDS = int(os.environ.get("JWT_TTL_SECONDS", "28800"))
    COOKIE_NAME = "maa_session"
    RATELIMIT_STORAGE_URI = "memory://"
    RATELIMIT_ENABLED = True
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024
    SIM_SEED = int(os.environ.get("SIM_SEED", "7"))
    SIM_RUN_THREAD = True
    RESCORE_THREAD = True
    MODELS_DIR = os.environ.get("MODELS_DIR", str(ROOT / "models_store"))
    PUBLIC_DIR = os.environ.get("PUBLIC_DIR", str(ROOT / "data_public"))
    LOG_DIR = os.environ.get("LOG_DIR", str(ROOT / "logs"))  # access log with request ids (see app/obs.py)
    LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
    BACKUP_DIR = os.environ.get("BACKUP_DIR", str(ROOT / "backups"))  # python -m app.cli backup
    ENV = os.environ.get("MAA_ENV", "development")  # "production" turns the demo account and its login hint off
    COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"  # set to 1 when the site is served over https
    HOST = "127.0.0.1"  # local only, never 0.0.0.0
    PORT = int(os.environ.get("API_PORT", "5000"))
