from django.apps import AppConfig
from django.db.models.signals import post_migrate


class MarketConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'jmarket'

    def ready(self):
        from .db_security import enable_rls_after_migrate
        from . import level  # noqa: F401  거래완료 경험치 훅 등록

        post_migrate.connect(
            enable_rls_after_migrate,
            dispatch_uid="jmarket_enable_rls"
        )
