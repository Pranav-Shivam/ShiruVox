import pytest
from fastapi import HTTPException, status

from core.utils.api_status_mapping import ApiResponse, bad_request, created, no_content, not_found, ok


def test_ok_wraps_data_with_success_true():
    response = ok({"id": "abc"}, message="Fetched.")

    assert isinstance(response, ApiResponse)
    assert response.success is True
    assert response.message == "Fetched."
    assert response.data == {"id": "abc"}


def test_created_defaults_message():
    response = created({"id": "abc"})

    assert response.message == "Created"


def test_no_content_has_no_data():
    response = no_content("Removed.")

    assert response.data is None
    assert response.success is True


def test_not_found_raises_404():
    exc = not_found("Widget xyz not found.")

    assert isinstance(exc, HTTPException)
    assert exc.status_code == status.HTTP_404_NOT_FOUND
    assert exc.detail == "Widget xyz not found."


def test_bad_request_raises_400():
    exc = bad_request("Bad input.")

    assert exc.status_code == status.HTTP_400_BAD_REQUEST
