"""Configurações centrais da aplicação."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
BACKUP_DIR = DATA_DIR / "backups"

for _d in (DATA_DIR, UPLOAD_DIR, BACKUP_DIR):
    _d.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{(DATA_DIR / 'pedagogico.db').as_posix()}",
)

SECRET_KEY = os.getenv(
    "APP_SECRET_KEY",
    "dev-pedagogico-secret-key-change-in-production-2026",
)

SESSION_COOKIE_NAME = "pedagogico_session"
SESSION_MAX_AGE_SECONDS = 60 * 60 * 8  # 8 horas

# Regras fundamentais de pontuação
INITIAL_SCORE = 10.0
MIN_SCORE = 0.0
MAX_SCORE = 10.0
MAX_DEDUCTION_PER_OCCURRENCE = 2.0
