from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Response, UploadFile

from api.v1.documents.request import AssignTagRequest
from api.v1.documents.response import DocumentResponse, DocumentTagsResponse
from app.documents.repository import DocumentRepository, TagRepository
from app.documents.service import DocumentService, DocumentStorageMissingError
from core.db import get_db_client
from core.security import get_current_user_id, get_session_llm_override
from core.utils.api_status_mapping import ApiResponse, bad_request, created, no_content, not_found, ok

router = APIRouter(tags=["Documents"])
_service = DocumentService()
_documents = DocumentRepository()
_tags = TagRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]
SessionLlm = Annotated[tuple[Optional[str], Optional[str]], Depends(get_session_llm_override)]


def _to_response(doc) -> DocumentResponse:
    return DocumentResponse(id=doc.id, title=doc.title, filename=doc.filename, page_count=doc.page_count, status=doc.status)


@router.post(
    "/upload",
    response_model=ApiResponse[DocumentResponse],
    status_code=201,
    summary="Upload a PDF",
    description="Uploads a PDF, extracts text page by page, chunks and embeds it for retrieval.",
)
def upload(file: UploadFile, client: DBClient, user_id: CurrentUserId, session_llm: SessionLlm):
    pdf_bytes = file.file.read()
    session_provider, session_api_key = session_llm
    document = _service.ingest_pdf(
        client, user_id, file.filename, pdf_bytes, provider_name=session_provider, api_key=session_api_key
    )
    message = "Document uploaded, but processing failed." if document.status == "failed" else "Document uploaded."
    return created(_to_response(document), message=message)


@router.get(
    "",
    response_model=ApiResponse[list[DocumentResponse]],
    summary="List my documents",
    description="Returns all documents owned by the current user.",
)
def list_documents(client: DBClient, user_id: CurrentUserId):
    docs = _documents.list_by_user(client, user_id)
    return ok([_to_response(d) for d in docs], message="Documents retrieved.")


@router.get(
    "/{document_id}",
    response_model=ApiResponse[DocumentResponse],
    summary="Get a document",
    description="Returns a single document by id.",
)
def get_document(document_id: str, client: DBClient, user_id: CurrentUserId):
    doc = _documents.get_by_id(client, document_id)
    if doc is None or doc.user_id != user_id:
        raise not_found("Document not found.")
    return ok(_to_response(doc), message="Document retrieved.")


@router.get(
    "/{document_id}/tags",
    response_model=ApiResponse[DocumentTagsResponse],
    summary="List a document's tags",
    description="Returns the tags assigned to a document.",
)
def list_tags(document_id: str, client: DBClient, user_id: CurrentUserId):
    doc = _documents.get_by_id(client, document_id)
    if doc is None or doc.user_id != user_id:
        raise not_found("Document not found.")
    tags = _tags.list_for_document(client, document_id)
    return ok(DocumentTagsResponse(document_id=document_id, tags=[t.name for t in tags]), message="Tags retrieved.")


@router.get(
    "/{document_id}/pages/{page_number}/image",
    summary="Get a rendered image of a PDF page",
    description="Renders the given page of the document's original PDF as a PNG image, on demand.",
)
def get_page_image(document_id: str, page_number: int, client: DBClient, user_id: CurrentUserId):
    doc = _documents.get_by_id(client, document_id)
    if doc is None or doc.user_id != user_id:
        raise not_found("Document not found.")
    try:
        png_bytes = _service.render_page_image(doc, page_number)
    except (DocumentStorageMissingError, ValueError):
        raise not_found("Page image not available.")
    return Response(content=png_bytes, media_type="image/png")


@router.delete(
    "/{document_id}",
    response_model=ApiResponse,
    summary="Delete a document",
    description="Deletes a document's chunks, tags, notes, conversations, and page summaries, then soft-deletes it.",
)
def delete_document(document_id: str, client: DBClient, user_id: CurrentUserId):
    doc = _documents.get_by_id(client, document_id)
    if doc is None or doc.user_id != user_id:
        raise not_found("Document not found.")
    _service.delete_document(client, user_id, document_id)
    return no_content(message="Document deleted.")


@router.post(
    "/{document_id}/refresh",
    response_model=ApiResponse[DocumentResponse],
    summary="Refresh a document",
    description=(
        "Re-runs ingestion from the originally uploaded PDF, replacing this document's "
        "chunks and embeddings, without deleting the document itself."
    ),
)
def refresh_document(document_id: str, client: DBClient, user_id: CurrentUserId, session_llm: SessionLlm):
    doc = _documents.get_by_id(client, document_id)
    if doc is None or doc.user_id != user_id:
        raise not_found("Document not found.")
    session_provider, session_api_key = session_llm
    try:
        document = _service.refresh_document(
            client, user_id, document_id, provider_name=session_provider, api_key=session_api_key
        )
    except DocumentStorageMissingError as exc:
        raise bad_request(str(exc))
    message = "Document refreshed, but processing failed." if document.status == "failed" else "Document refreshed."
    return ok(_to_response(document), message=message)


@router.post(
    "/{document_id}/tags",
    response_model=ApiResponse[DocumentTagsResponse],
    summary="Assign a tag to a document",
    description="Creates the tag if it doesn't exist for this user, then assigns it to the document.",
)
def assign_tag(document_id: str, payload: AssignTagRequest, client: DBClient, user_id: CurrentUserId):
    doc = _documents.get_by_id(client, document_id)
    if doc is None or doc.user_id != user_id:
        raise not_found("Document not found.")
    tag = _tags.get_or_create(client, user_id, payload.name)
    _tags.assign(client, document_id, tag.id)
    tags = _tags.list_for_document(client, document_id)
    return ok(DocumentTagsResponse(document_id=document_id, tags=[t.name for t in tags]), message="Tag assigned.")
