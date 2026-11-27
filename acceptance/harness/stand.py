# -*- coding: utf-8 -*-
"""Настройка локального стенда испытаний: отдельная база PostgreSQL и ClamAV."""
import json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = Path(os.environ.get("SPORTADMIN_BACKEND", r"C:\Users\PS-WORK\Desktop\чатгпт\SportAdmin\Сайт\backend"))
ENV_FILE = HERE / "stand.env"

DEFAULTS = {
    "POSTGRES_HOST": "127.0.0.1",
    "POSTGRES_PORT": "5432",
    "POSTGRES_DB": "sportadmin_acc",
    "POSTGRES_USER": "sportadmin",
    "POSTGRES_PASSWORD": "testpass",
    "POSTGRES_SSLMODE": "disable",
    "SPORTADMIN_DEMO": "1",
    "DJANGO_DEBUG": "0",
    "DOCUMENTS_ENABLED": "1",
    "MEDICAL_ENABLED": "0",
    "CLAMAV_HOST": "127.0.0.1",
    "CLAMAV_PORT": "3310",
    "PUBLIC_LEADS_ENABLED": "1",
    "PUBLIC_CLIENT_SIGNUP_ENABLED": "1",
    "PUBLIC_ANALYTICS_ENABLED": "1",
    "CONSENT_VERSION": "acceptance-2026",
    "DJANGO_ALLOWED_HOSTS": "127.0.0.1,localhost",
    "DJANGO_CSRF_ORIGINS": "http://127.0.0.1:8013,http://localhost:8013",
}


def data_key():
    from cryptography.fernet import Fernet
    if ENV_FILE.exists():
        saved = json.loads(ENV_FILE.read_text(encoding="utf-8"))
    else:
        saved = {}
    if not saved.get("SPORTADMIN_DATA_KEYS"):
        saved["SPORTADMIN_DATA_KEYS"] = Fernet.generate_key().decode("ascii")
        ENV_FILE.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
    return saved["SPORTADMIN_DATA_KEYS"]


def configure():
    for name, value in DEFAULTS.items():
        os.environ.setdefault(name, value)
    os.environ.setdefault("SPORTADMIN_DATA_KEYS", data_key())
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "sportadmin.settings")
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    os.chdir(BACKEND)
    import django
    django.setup()
    return django