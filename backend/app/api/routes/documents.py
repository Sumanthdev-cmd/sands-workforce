from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies.auth import CurrentUser
from app.db.session import get_db
from app.schemas.documents import (
    DocumentCompleteRequest,
    DocumentResponse,
    DocumentUpdateRequest,
    DocumentUploadRequest,
    DocumentVerifyRequest,
    PresignedDownloadResponse,
    PresignedUploadResponse,
)
from app.services.document_service import (
    complete_upload,
    list_documents,
    prepare_download,
    prepare_preview,
    prepare_upload,
    update_document,
    verify_document,
)


router = APIRouter(
    prefix="/documents",
    tags=["Documents"],
)

DatabaseSession = Annotated[
    Session,
    Depends(get_db),
]


# document-owner-names-v1
@router.get("/owner-options")
def document_owner_options(
    current_user: CurrentUser,
    database: DatabaseSession,
    owner_type: str,
    search: str = Query("", max_length=180),
):
    from fastapi import HTTPException
    from sqlalchemy import text
    from app.services.document_service import is_document_manager

    # These are fixed server-side queries. Only names, record references and
    # the ID needed to link a document are returned.
    lookups = {
        "EMPLOYEE": """SELECT e.id, concat_ws(' ', e.first_name, e.last_name) AS name,
                              u.employee_code AS reference
                         FROM employees e JOIN users u ON u.id=e.user_id AND u.organization_id=e.organization_id
                        WHERE e.organization_id=:org""",
        "OUTLET": "SELECT id, name, code AS reference FROM outlets WHERE organization_id=:org",
        "VEHICLE": "SELECT id, registration_number AS name, code AS reference FROM vehicles WHERE organization_id=:org",
        "PROPERTY": "SELECT id, name, code AS reference FROM property_assets WHERE organization_id=:org",
        "EXPENSE": "SELECT id, title AS name, claim_number AS reference FROM expense_claims WHERE organization_id=:org",
    }
    lookup = lookups.get(owner_type)
    if lookup is None:
        raise HTTPException(422, "Select a supported document owner type.")

    params = {"org": current_user.organization_id, "term": search.strip()}
    if not is_document_manager(database, current_user):
        if owner_type != "EMPLOYEE":
            raise HTTPException(403, "Document manager access is required for this owner type.")
        lookup += " AND u.id=:user_id"
        params["user_id"] = current_user.id

    rows = database.execute(text(
        f"SELECT id, name, reference FROM ({lookup}) AS owners "
        "WHERE strpos(lower(concat_ws(' ', name, reference)), lower(:term)) > 0 "
        "ORDER BY lower(name), reference, id LIMIT 51"
    ), params).mappings().all()
    return {
        "items": [
            {"id": row["id"], "label": f"{row['name']} · {row['reference']}" if row["reference"] else row["name"]}
            for row in rows[:50]
        ],
        "has_more": len(rows) > 50,
    }


@router.post(
    "/presign-upload",
    response_model=PresignedUploadResponse,
)
def create_document_upload_url(
    payload: DocumentUploadRequest,
    current_user: CurrentUser,
    database: DatabaseSession,
) -> PresignedUploadResponse:
    return prepare_upload(
        database,
        user=current_user,
        payload=payload,
    )


@router.post(
    "/{document_id}/complete",
    response_model=DocumentResponse,
)
def complete_document_upload(
    document_id: UUID,
    payload: DocumentCompleteRequest,
    current_user: CurrentUser,
    database: DatabaseSession,
) -> DocumentResponse:
    return complete_upload(
        database,
        user=current_user,
        document_id=document_id,
        etag=payload.etag,
    )


@router.get(
    "",
    response_model=list[DocumentResponse],
)
def read_documents(
    current_user: CurrentUser,
    database: DatabaseSession,
    owner_type: str | None = Query(default=None),
    owner_id: UUID | None = Query(default=None),
    category: str | None = Query(default=None),
    expiring_only: bool = Query(default=False),
) -> list[DocumentResponse]:
    return list_documents(
        database,
        user=current_user,
        owner_type=owner_type,
        owner_id=owner_id,
        category=category,
        expiring_only=expiring_only,
    )


@router.patch(
    "/{document_id}",
    response_model=DocumentResponse,
)
def edit_document(
    document_id: UUID,
    payload: DocumentUpdateRequest,
    current_user: CurrentUser,
    database: DatabaseSession,
) -> DocumentResponse:
    return update_document(
        database,
        user=current_user,
        document_id=document_id,
        payload=payload,
    )


@router.post(
    "/{document_id}/verify",
    response_model=DocumentResponse,
)
def verify_stored_document(
    document_id: UUID,
    payload: DocumentVerifyRequest,
    current_user: CurrentUser,
    database: DatabaseSession,
) -> DocumentResponse:
    return verify_document(
        database,
        user=current_user,
        document_id=document_id,
        payload=payload,
    )


@router.get(
    "/{document_id}/download-url",
    response_model=PresignedDownloadResponse,
)
def create_document_download_url(
    document_id: UUID,
    current_user: CurrentUser,
    database: DatabaseSession,
) -> PresignedDownloadResponse:
    return prepare_download(
        database,
        user=current_user,
        document_id=document_id,
    )



@router.get(
    "/{document_id}/preview-url",
    response_model=PresignedDownloadResponse,
)
def create_document_preview_url(
    document_id: UUID,
    current_user: CurrentUser,
    database: DatabaseSession,
) -> PresignedDownloadResponse:
    return prepare_preview(
        database,
        user=current_user,
        document_id=document_id,
    )
