"""상품 거래 상태(status)와 구매자(reserved_buyer).

Supabase DB에는 예전 버전 코드가 같은 이름의 컬럼과 제약을 이미 만들어 두었다.
그래서 컬럼·제약이 **없을 때만** 추가하는 연산을 쓴다. 새 DB(테스트 등)에서는 평소처럼 추가된다.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def _table(model, schema_editor):
    return model._meta.db_table


class AddFieldIfMissing(migrations.AddField):

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        model = to_state.apps.get_model(app_label, self.model_name)
        column = model._meta.get_field(self.name).column
        connection = schema_editor.connection
        with connection.cursor() as cursor:
            existing = {
                col.name
                for col in connection.introspection.get_table_description(
                    cursor, _table(model, schema_editor)
                )
            }
        if column in existing:
            return
        super().database_forwards(app_label, schema_editor, from_state, to_state)


class AddConstraintIfMissing(migrations.AddConstraint):

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        model = to_state.apps.get_model(app_label, self.model_name)
        connection = schema_editor.connection
        with connection.cursor() as cursor:
            existing = connection.introspection.get_constraints(
                cursor, _table(model, schema_editor)
            )
        if self.constraint.name in existing:
            return
        super().database_forwards(app_label, schema_editor, from_state, to_state)


class Migration(migrations.Migration):

    dependencies = [
        ("jmarket", "0004_enable_rls"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        AddFieldIfMissing(
            model_name="product",
            name="status",
            field=models.CharField(
                choices=[("selling", "판매중"), ("reserved", "예약중"), ("sold", "거래완료")],
                default="selling",
                max_length=20,
            ),
        ),
        AddFieldIfMissing(
            model_name="product",
            name="reserved_buyer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="bought_products",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        AddConstraintIfMissing(
            model_name="product",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(reserved_buyer__isnull=True, status="selling")
                    | models.Q(reserved_buyer__isnull=False, status__in=["reserved", "sold"])
                ),
                name="product_status_buyer_consistent",
            ),
        ),
        AddConstraintIfMissing(
            model_name="product",
            constraint=models.CheckConstraint(
                condition=~models.Q(seller=models.F("reserved_buyer")),
                name="product_no_self_buyer",
            ),
        ),
    ]
