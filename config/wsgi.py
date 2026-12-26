import os

from django.core.wsgi import get_wsgi_application

settings_module = os.environ.get("DJANGO_SETTINGS_MODULE")

if not settings_module:
    raise RuntimeError("DJANGO_SETTINGS_MODULE must be explicitly configured.")

application = get_wsgi_application()
