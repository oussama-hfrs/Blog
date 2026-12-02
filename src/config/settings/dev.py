from .base import *

DEBUG = env.bool("DEBUG", default=True)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["127.0.0.1", "localhost"])

MAILERS = {
    "default": {
        "BACKEND": env(
            "MAILER_BACKEND",
            default="django.core.mail.backends.console.EmailBackend",
        ),
    },
}
