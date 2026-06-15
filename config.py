"""
Конфигурация приложения IT Career Navigator.

Все секреты и настройки читаются из переменных окружения (.env),
с разумными значениями по умолчанию для локальной разработки.
"""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"

# Каталог для постоянных данных (БД, секретный ключ).
# На Railway при подключённом томе используется его путь (RAILWAY_VOLUME_MOUNT_PATH),
# иначе — локальный instance/. Можно переопределить через DATA_DIR.
_data_dir_env = os.environ.get("DATA_DIR") or os.environ.get("RAILWAY_VOLUME_MOUNT_PATH")
DATA_DIR = Path(_data_dir_env) if _data_dir_env else INSTANCE_DIR

# Загружаем .env, если он есть рядом с проектом
load_dotenv(BASE_DIR / ".env")


def _default_db_uri() -> str:
    """SQLite-путь в формате, корректном для Windows и Unix."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db_path = (DATA_DIR / "app.db").as_posix()
    return f"sqlite:///{db_path}"


def _get_or_create_secret_key() -> str:
    """
    Берёт SECRET_KEY из окружения. Если он не задан — генерирует случайный ключ
    и сохраняет в DATA_DIR/secret_key, чтобы сессии переживали перезапуск.
    Так мы не используем общий захардкоженный секрет (риск подделки сессий).

    На эфемерной ФС (Railway без тома) ключ будет пересоздаваться при каждом
    деплое — для продакшена задайте SECRET_KEY в переменных окружения.
    """
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    key_file = DATA_DIR / "secret_key"
    if key_file.exists():
        return key_file.read_text(encoding="utf-8").strip()
    new_key = secrets.token_hex(32)
    key_file.write_text(new_key, encoding="utf-8")
    return new_key


def _flag(name: str, default: str = "0") -> bool:
    return os.environ.get(name, default) == "1"


class Config:
    # --- Безопасность / сессии ---
    SECRET_KEY = _get_or_create_secret_key()
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    # Secure-флаги по умолчанию выключены для локальной разработки по HTTP.
    # В продакшене (HTTPS) установите COOKIE_SECURE=1 в окружении.
    SESSION_COOKIE_SECURE = _flag("COOKIE_SECURE")
    REMEMBER_COOKIE_SECURE = _flag("COOKIE_SECURE")
    WTF_CSRF_TIME_LIMIT = None  # токен живёт в рамках сессии

    # --- База данных ---
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", _default_db_uri())
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Для SQLite под несколькими потоками gunicorn увеличиваем busy-timeout,
    # чтобы параллельные записи не падали с "database is locked".
    # (WAL включается отдельно в app/__init__.py через событие connect.)
    if SQLALCHEMY_DATABASE_URI.startswith("sqlite"):
        SQLALCHEMY_ENGINE_OPTIONS = {
            "connect_args": {"timeout": 30},
            "pool_pre_ping": True,
        }
    else:
        SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # --- Gemini API ---
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    GEMINI_TIMEOUT = int(os.environ.get("GEMINI_TIMEOUT", "120"))

    # --- Учётная запись администратора (создаётся при первом запуске) ---
    ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
    ADMIN_FULL_NAME = os.environ.get("ADMIN_FULL_NAME", "Администратор")
