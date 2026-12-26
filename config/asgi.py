"""
ASGI config for config project.

It exposes the ASGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/howto/deployment/asgi/
"""

import os

from django.core.asgi import get_asgi_application

settings_module = os.environ.get("DJANGO_SETTINGS_MODULE")

if not settings_module:
    raise RuntimeError("DJANGO_SETTINGS_MODULE must be explicitly configured.")

application = get_asgi_application()
