# -*- coding: utf-8 -*-
"""Стенд с макетом Яндекса: подменяет адреса API в процессе сервера."""
import sys, threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stand
stand.configure()

from club import marketing
import yandex_mock

marketing.METRIKA = "http://127.0.0.1:8021"
marketing.DIRECT = "http://127.0.0.1:8021/direct"
yandex_mock.serve(8021)

from waitress import serve
from sportadmin.wsgi import application

print("yandex stand on 8014", flush=True)
serve(application, host="127.0.0.1", port=8014, threads=8)