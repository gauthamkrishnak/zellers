import os
from urllib.parse import urlsplit

from dotenv import load_dotenv

load_dotenv()

PRODUCTION = os.getenv("APP_ENV") == "production"
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]

if PRODUCTION:
    for origin in ALLOWED_ORIGINS:
        url = urlsplit(origin)
        if (
            url.scheme != "https" or not url.hostname or url.username or url.password
            or url.path or url.query or url.fragment or "*" in origin
        ):
            raise RuntimeError("CORS_ALLOWED_ORIGINS must contain exact HTTPS origins")
    if not ALLOWED_ORIGINS:
        raise RuntimeError("CORS_ALLOWED_ORIGINS is required in production")
else:
    ALLOWED_ORIGINS.extend(["http://localhost:5173", "http://127.0.0.1:5173"])
