# -*- coding: utf-8 -*-
"""manage.py с окружением стенда испытаний."""
import sys

import stand
stand.configure()

from django.core.management import execute_from_command_line

if __name__ == "__main__":
    execute_from_command_line(sys.argv)