"""Настройки из окружения. Секретов в коде и в репозитории нет."""
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str = os.environ.get("DMD_DATABASE_URL", "postgresql+psycopg://dmd:dmd@127.0.0.1:5432/dmd")
    descriptions_dir: Path = Path(os.environ.get("DMD_DESCRIPTIONS_DIR", Path(__file__).resolve().parents[3] / "descriptions"))
    # ТЗ 4.1: автозавершение по бездействию (для клинических ролей по умолчанию 30 минут), блокировка после N неудачных попыток.
    session_idle_minutes: int = int(os.environ.get("DMD_SESSION_IDLE_MINUTES", "30"))
    session_remember_days: int = int(os.environ.get("DMD_SESSION_REMEMBER_DAYS", "14"))
    lock_after_failures: int = int(os.environ.get("DMD_LOCK_AFTER_FAILURES", "5"))
    lock_minutes: int = int(os.environ.get("DMD_LOCK_MINUTES", "15"))
    password_min_length: int = int(os.environ.get("DMD_PASSWORD_MIN_LENGTH", "10"))
    # Вход в роли без пароля для испытаний (песочница). ВЫКЛЮЧЕН по умолчанию: без пароля учётная запись никак не защищена.
    # Включается только переменной окружения DMD_TEST_LOGIN=1 — на боевом сервере её нет. Роли с requires_password (администратор Платформы) так не входят.
    test_login: bool = os.environ.get("DMD_TEST_LOGIN", "0") == "1"
    # Часовой пояс поликлиники: от него зависят сетка записи на приём и «сегодня». На боевом сервере — Asia/Tashkent.
    timezone: str = os.environ.get("DMD_TIMEZONE", "UTC")
    cookie_secure: bool = os.environ.get("DMD_COOKIE_SECURE", "1") == "1"


settings = Settings()
