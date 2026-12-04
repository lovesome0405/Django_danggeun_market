"""테스트 전용 설정: 운영 Postgres 대신 SQLite 메모리 DB를 쓴다.

실행: python manage.py test --settings=config.test_settings
"""

from .settings import *  # noqa: F401,F403

SECRET_KEY = "test-only-secret-key"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

STORAGES = {
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}
