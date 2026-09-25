import json

import pytest
from fastapi.testclient import TestClient

from api.v1.eval.routes import get_eval_repository
from app.eval.repository import EvalRunRepository
from core.security.jwt import create_access_token
from main import app
from tests.api.eval.helpers import make_run, validate_against_schema, write_run


@pytest.fixture
def results_dir(tmp_path):
    directory = tmp_path / "results"
    directory.mkdir()
    app.dependency_overrides[get_eval_repository] = lambda: EvalRunRepository(str(directory))
    yield directory
    app.dependency_overrides.pop(get_eval_repository, None)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def headers():
    return {"Authorization": f"Bearer {create_access_token({'sub': 'eval-user', 'email': 'e@example.com'})}"}


def test_helper_run_is_schema_valid():
    pytest.importorskip("jsonschema")
    validate_against_schema(make_run())


def test_list_runs_newest_first_without_samples(client, headers, results_dir):
    write_run(results_dir, make_run("old", created_at="2026-01-01T00:00:00Z"))
    newer = make_run("new", created_at="2026-02-01T00:00:00Z")
    newer["config"]["name"] = "hyde"
    newer["judge"]["model"] = "j2"
    write_run(results_dir, newer)

    response = client.get("/api/v1/eval/runs", headers=headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert [r["run_id"] for r in data] == ["new", "old"]
    first = data[0]
    assert first["config"]["name"] == "hyde"
    assert first["judge"]["model"] == "j2"
    assert first["dataset"]["n_items"] == 1
    assert first["metrics"]["aggregate"]["faithfulness"] == 0.9
    assert first["latency"]["p95_ms"] == 200.0
    assert "samples" not in first


def test_list_ignores_non_run_files(client, headers, results_dir):
    write_run(results_dir, make_run("good"))
    (results_dir / "run.schema.json").write_text(json.dumps({"title": "schema"}), encoding="utf-8")
    (results_dir / "README.md").write_text("# readme", encoding="utf-8")
    (results_dir / "broken.json").write_text("{not json", encoding="utf-8")
    (results_dir / "other.json").write_text(json.dumps({"hello": "world"}), encoding="utf-8")
    (results_dir / "mismatch.json").write_text(json.dumps(make_run("someone-else")), encoding="utf-8")
    bad = make_run("badscore")
    bad["metrics"]["aggregate"]["faithfulness"] = 7
    write_run(results_dir, bad)

    response = client.get("/api/v1/eval/runs", headers=headers)

    assert response.status_code == 200
    assert [r["run_id"] for r in response.json()["data"]] == ["good"]


def test_list_empty_when_results_dir_missing(client, headers, tmp_path):
    app.dependency_overrides[get_eval_repository] = lambda: EvalRunRepository(str(tmp_path / "nope"))
    try:
        response = client.get("/api/v1/eval/runs", headers=headers)
    finally:
        app.dependency_overrides.pop(get_eval_repository, None)

    assert response.status_code == 200
    assert response.json()["data"] == []


def test_get_run_returns_full_run(client, headers, results_dir):
    run = make_run("run-a")
    write_run(results_dir, run)

    response = client.get("/api/v1/eval/runs/run-a", headers=headers)

    assert response.status_code == 200
    assert response.json()["data"] == run


def test_get_unknown_run_is_404(client, headers, results_dir):
    assert client.get("/api/v1/eval/runs/missing", headers=headers).status_code == 404


def test_get_non_run_json_is_404(client, headers, results_dir):
    (results_dir / "run.schema.json").write_text(json.dumps({"title": "schema"}), encoding="utf-8")

    assert client.get("/api/v1/eval/runs/run.schema", headers=headers).status_code == 404


@pytest.mark.parametrize("run_id", ["..", "..%2F..%2Fsecret", "%2E%2E%2Fsecret", "a%5Cb", "a%00b", "a b", "..%5C..%5Csecret"])
def test_get_traversal_attempts_are_404(client, headers, results_dir, run_id):
    # A valid run one level above the results dir must not be reachable.
    write_run(results_dir.parent, make_run("secret"))

    response = client.get(f"/api/v1/eval/runs/{run_id}", headers=headers)

    assert response.status_code == 404


def test_auth_required(client, results_dir):
    write_run(results_dir, make_run("run-a"))
    bad = {"Authorization": "Bearer not-a-token"}

    assert client.get("/api/v1/eval/runs", headers=bad).status_code == 401
    assert client.get("/api/v1/eval/runs/run-a", headers=bad).status_code == 401
    # Missing header is rejected by FastAPI's required-Header validation, same as other routes.
    assert client.get("/api/v1/eval/runs").status_code == 422
    assert client.get("/api/v1/eval/runs/run-a").status_code == 422
