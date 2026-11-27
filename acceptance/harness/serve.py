# -*- coding: utf-8 -*-
"""Запуск Django под Waitress с окружением стенда. Порт по умолчанию 8013."""
import sys

import stand
stand.configure()

from waitress import serve
from sportadmin.wsgi import application

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8013
print("serving on", port, flush=True)
serve(application, host="127.0.0.1", port=port, threads=8)