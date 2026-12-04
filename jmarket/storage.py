import os
import uuid

from supabase import create_client


SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

BUCKET_NAME = "product-images"

_client = None


def get_supabase():
    """첫 업로드 때 클라이언트를 만든다 (키 없는 테스트 환경에서도 앱이 뜨도록)."""

    global _client

    if _client is None:
        _client = create_client(
            SUPABASE_URL,
            SUPABASE_KEY
        )

    return _client


def upload_product_image(uploaded_file, user_id):

    extension = (
        uploaded_file.name
        .split(".")[-1]
        .lower()
    )

    file_name = (
        f"{uuid.uuid4().hex}.{extension}"
    )

    file_path = (
        f"products/{user_id}/{file_name}"
    )

    supabase = get_supabase()

    supabase.storage.from_(
        BUCKET_NAME
    ).upload(
        path=file_path,
        file=uploaded_file.read(),
        file_options={
            "content-type": uploaded_file.content_type,
            "upsert": "false",
        }
    )

    return (
        supabase.storage
        .from_(BUCKET_NAME)
        .get_public_url(file_path)
    )