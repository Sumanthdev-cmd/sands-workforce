import re
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.dependencies.auth import CurrentUser
from app.db.session import get_db
from app.services.document_service import role_codes, safe_file_name
from app.services.storage_service import (
    create_download_url,
    create_preview_url,
    get_s3_client,
    get_storage_config,
)

router = APIRouter(prefix="/guidelines", tags=["Guidelines"])
Database = Annotated[Session, Depends(get_db)]
GUIDELINE_ROLES = {"ADMIN", "GM", "MD"}
MAX_FILE_BYTES = 10 * 1024 * 1024
INLINE_TYPES = {
    ".pdf": ("application/pdf", b"%PDF-"),
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
}
OFFICE_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


def require_role(database: Session, user, allowed: set[str]) -> None:
    if not role_codes(database, user).intersection(allowed):
        raise HTTPException(403, "You do not have permission for this Guidelines action.")


@router.get("")
def list_guidelines(user: CurrentUser, database: Database):
    require_role(database, user, GUIDELINE_ROLES)
    rows = database.execute(
        text("""
            SELECT id, title, file_name, uploaded_at
            FROM guideline_documents
            WHERE organization_id = :organization_id AND deleted_at IS NULL
            ORDER BY uploaded_at DESC, id DESC
        """),
        {"organization_id": user.organization_id},
    ).mappings()
    return [dict(row) for row in rows]


@router.post("", status_code=201)
def upload_guideline(
    user: CurrentUser,
    database: Database,
    title: Annotated[str, Form(max_length=180)],
    document: Annotated[UploadFile, File()],
    upload_id: Annotated[UUID | None, Form()] = None,
):
    require_role(database, user, GUIDELINE_ROLES)
    clean_title = title.strip()
    if not clean_title:
        raise HTTPException(422, "Enter a document title.")
    file_name = re.sub(r"[^a-zA-Z0-9._-]", "_", safe_file_name(document.filename or ""))[-255:]
    extension = Path(file_name).suffix.lower()
    if extension in INLINE_TYPES:
        content_type, signature = INLINE_TYPES[extension]
    elif extension in OFFICE_TYPES:
        content_type, signature = OFFICE_TYPES[extension], b"PK\x03\x04"
    else:
        raise HTTPException(415, "Choose a PDF, PNG, JPG, DOCX, XLSX, or PPTX file.")

    data = document.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "Guidelines documents must be 10 MB or smaller.")
    if not data.startswith(signature):
        raise HTTPException(415, "The file content does not match its extension.")

    document_id = upload_id or uuid4()
    key = f"organizations/{user.organization_id}/guidelines/{document_id}/{file_name}"
    try:
        bucket, _ = get_storage_config()
        storage = get_s3_client()
    except (BotoCoreError, ClientError, RuntimeError) as exc:
        raise HTTPException(503, "Document storage is unavailable. Try uploading again.") from exc

    row = database.execute(
        text("""
            INSERT INTO guideline_documents
                (id, organization_id, title, file_name, content_type,
                 storage_bucket, storage_key, uploaded_by_user_id)
            VALUES
                (:id, :organization_id, :title, :file_name, :content_type,
                 :bucket, :key, :user_id)
            ON CONFLICT (id) DO NOTHING
            RETURNING id, title, file_name, uploaded_at
        """),
        {"id": document_id, "organization_id": user.organization_id, "title": clean_title,
         "file_name": file_name, "content_type": content_type, "bucket": bucket,
         "key": key, "user_id": user.id},
    ).mappings().one_or_none()
    if row is None:
        existing = database.execute(
            text("""
                SELECT id, title, file_name, uploaded_at
                FROM guideline_documents
                WHERE id = :id AND organization_id = :organization_id
                  AND uploaded_by_user_id = :user_id AND deleted_at IS NULL
            """),
            {"id": document_id, "organization_id": user.organization_id, "user_id": user.id},
        ).mappings().one_or_none()
        if existing is None or existing["title"] != clean_title or existing["file_name"] != file_name:
            raise HTTPException(409, "This upload attempt cannot be reused. Start a new upload.")
        return dict(existing)
    try:
        storage.put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type)
    except (BotoCoreError, ClientError, RuntimeError) as exc:
        database.rollback()
        raise HTTPException(503, "Document storage is unavailable. Try uploading again.") from exc
    database.commit()
    return dict(row)


@router.get("/{document_id}/view")
def view_guideline(document_id: UUID, user: CurrentUser, database: Database, response: Response):
    require_role(database, user, GUIDELINE_ROLES)
    row = database.execute(
        text("""
            SELECT file_name, content_type, storage_bucket, storage_key
            FROM guideline_documents
            WHERE id = :id AND organization_id = :organization_id AND deleted_at IS NULL
        """),
        {"id": document_id, "organization_id": user.organization_id},
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Guideline document not found.")

    options = dict(bucket=row["storage_bucket"], key=row["storage_key"],
                   file_name=row["file_name"], expires_in=120)
    try:
        if row["content_type"] in OFFICE_TYPES.values():
            url = create_download_url(**options)
        else:
            url = create_preview_url(**options, content_type=row["content_type"])
    except (BotoCoreError, ClientError, RuntimeError) as exc:
        raise HTTPException(503, "Could not open this document. Try again.") from exc
    response.headers["Cache-Control"] = "no-store"
    return {"url": url}


@router.delete("/{document_id}", status_code=204, response_class=Response)
def delete_guideline(document_id: UUID, user: CurrentUser, database: Database):
    require_role(database, user, {"MD"})
    deleted = database.execute(
        text("""
            UPDATE guideline_documents
            SET deleted_at = now(), deleted_by_user_id = :user_id
            WHERE id = :id AND organization_id = :organization_id AND deleted_at IS NULL
            RETURNING id
        """),
        {"id": document_id, "organization_id": user.organization_id, "user_id": user.id},
    ).scalar_one_or_none()
    if deleted is None:
        raise HTTPException(404, "Guideline document not found.")
    database.commit()
