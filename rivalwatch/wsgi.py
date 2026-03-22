"""WSGI config for RivalWatch project."""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'rivalwatch.settings')

application = get_wsgi_application()
