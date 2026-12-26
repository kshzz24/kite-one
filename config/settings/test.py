from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Load .env BEFORE base reads the environment. Real env vars (CI) win,
# because load_dotenv doesn't override variables that are already set.
load_dotenv(BASE_DIR / ".env")

from .base import *

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]
INSTALLED_APPS = [*INSTALLED_APPS]
