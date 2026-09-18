# backend/tests/api/pr_review/test_routes.py
#
# This module's router is intentionally NOT wired into api/v1/router.py yet
# (that shared file is edited separately - see tests/api/dictation/test_routes.py
# for the same setup and rationale). To still exercise the real HTTP layer
# (auth dependency, request validation, ApiResponse envelope) without touching
# that shared file, these tests mount the pr_review router on a throwaway
# FastAPI app instead of importing `main.app`.
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.v1.pr_review.routes import router as pr_review_router
from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.db import get_db_client
from core.security.jwt import create_access_token
from migrations.apply import apply_all

app = FastAPI()
app.include_router(pr_review_router, prefix="/api/v1/pr_review")
client = TestClient(app)

_DIFF = (
    "diff --git a/app/foo.py b/app/foo.py\n"
    "--- a/app/foo.py\n"
    "+++ b/app/foo.py\n"
    "@@ -1,2 +1,2 @@\n"
    "-def foo(): pass\n"
    "+def foo(): return 1\n"
)


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"prreview-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_analyze_endpoint_returns_structured_review():
    headers = _auth_header()

    response = client.post(
        "/api/v1/pr_review/analyze",
        headers=headers,
        json={"pr_title": "Fix foo()", "diff": _DIFF, "provider": "ollama"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert isinstance(data["classification"], str) and data["classification"]
    assert isinstance(data["must_fix"], list)
    assert isinstance(data["should_fix"], list)
    assert isinstance(data["minor"], list)
    assert isinstance(data["security"], list)
    assert 0 <= data["health_score"] <= 100
    assert data["effort_estimate"]["label"] in {"Low", "Medium", "High"}
    assert data["provider"] == "ollama"


def test_analyze_endpoint_requires_auth():
    response = client.post(
        "/api/v1/pr_review/analyze", json={"pr_title": "Fix foo()", "diff": _DIFF, "provider": "ollama"}
    )

    assert response.status_code == 422  # missing required Authorization header


def test_analyze_endpoint_rejects_unknown_provider():
    headers = _auth_header()

    response = client.post(
        "/api/v1/pr_review/analyze",
        headers=headers,
        json={"pr_title": "Fix foo()", "diff": _DIFF, "provider": "not-a-real-provider"},
    )

    assert response.status_code == 400


def test_analyze_endpoint_rejects_blank_diff():
    headers = _auth_header()

    response = client.post(
        "/api/v1/pr_review/analyze",
        headers=headers,
        json={"pr_title": "Fix foo()", "diff": "", "provider": "ollama"},
    )

    assert response.status_code == 422
