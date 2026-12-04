from django.db import migrations

from jmarket.db_security import enable_rls


def forwards(apps, schema_editor):
    enable_rls(schema_editor.connection)


class Migration(migrations.Migration):
    """Supabase Data API(anon key)로 테이블에 직접 접근하지 못하게 RLS를 켠다."""

    dependencies = [
        ("jmarket", "0003_goblin_pay"),
        ("admin", "0003_logentry_add_action_flag_choices"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("sessions", "0001_initial"),
    ]

    operations = [
        # 되돌릴 때 RLS를 끄면 다시 노출되므로 되돌리기는 아무것도 하지 않는다.
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
