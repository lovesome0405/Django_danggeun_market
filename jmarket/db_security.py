"""Supabase 보안: public 스키마의 모든 테이블에 RLS(Row Level Security)를 켠다.

왜 필요한가
- Supabase는 public 스키마 테이블을 Data API(PostgREST)로 자동 공개한다.
- RLS가 꺼져 있으면 공개용 anon key만으로 auth_user(비밀번호 해시), django_session,
  jmarket_wallet(잔액) 등을 읽고 수정할 수 있다.

왜 Django는 괜찮은가
- RLS를 켜고 정책(policy)을 만들지 않으면 anon/authenticated 역할은 아무 행도 못 본다.
- Django는 테이블 소유자(postgres)로 접속하고, 소유자는 RLS 적용을 받지 않는다.
"""

ENABLE_RLS_SQL = """
DO $$
DECLARE t record;
BEGIN
    FOR t IN
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = current_schema()
          AND c.relkind = 'r'
          AND NOT c.relrowsecurity
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t.relname);
    END LOOP;
END $$;
"""


def enable_rls(connection):
    """PostgreSQL에서만 실행한다. 이미 켜진 테이블은 건너뛰므로 여러 번 불러도 안전하다."""
    if connection.vendor != "postgresql":
        return
    with connection.cursor() as cursor:
        cursor.execute(ENABLE_RLS_SQL)


def enable_rls_after_migrate(sender, using, **kwargs):
    """post_migrate 훅: 나중에 새 테이블이 생겨도 migrate 때마다 자동으로 보호한다."""
    from django.db import connections

    enable_rls(connections[using])
