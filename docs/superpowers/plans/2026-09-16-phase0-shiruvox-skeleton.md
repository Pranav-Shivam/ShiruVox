# Phase 0 — ShiruVox Repo & Skeleton Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up the ShiruVox repo skeleton — backend core (settings, DB session, JWT utility, logging, response envelope) plus one real route (`/health`), and a frontend auth-gated shell — so every later phase builds feature modules on top of a working, tested foundation instead of scaffolding ad hoc.

**Architecture:** FastAPI backend split into `core/` (cross-cutting infra: settings, DB pool, JWT, logging, response envelope) and `api/v1/` (HTTP layer, one route module per concern, mounted through a single aggregator router). No feature module (`app/{module}`) exists yet — Phase 1 introduces the first one (`app/auth/`) and is where the full 4-layer pattern from `module-architecture.md` first gets exercised end-to-end. `/health` is infra, not a feature, so it skips the 4-layer split by design. Frontend is Vite + React + TS + Tailwind with a route guard (`ProtectedRoute`) reading a token from `localStorage` — no real login yet (that's Phase 1's `app/auth/`), just the shell the guard will plug into.

**Tech Stack:** Python 3.11+, FastAPI, pydantic v2 + pydantic-settings, psycopg 3 + psycopg_pool (Postgres), PyJWT, pytest + httpx. React 18 + TypeScript, Vite, Tailwind CSS, react-router-dom, Vitest + @testing-library/react.

**Spec:** `E:\Work\Product\ShiruVox\revamp_shiruvox.md` (Section 3, Phase 0), `C:\Users\prana\Downloads\module-architecture.md` (canonical layer *rules* — invariants, ApiResponse[T], soft delete, sort whitelist — binding for every module built from Phase 1 onward), and `E:\Work\Product\ShiruVox\backend_structure.txt` (canonical *file/folder naming and layout* — added mid-Phase-0, see "2026-09-16 restructure" ruling below; supersedes module-architecture.md's naming specifics — singular `route.py`/`service.py`/`schema.py`/`constant.py`/`enum.py` and flat `core/settings.py`/`core/logging.py`/`core/security.py` — wherever the two disagree. module-architecture.md's *invariants* are untouched).

**2026-09-16 restructure ruling:** User supplied `backend_structure.txt`, a reference layout from a different, unrelated project (domain modules like takeoff/estimate/glass_pricing/Okta/Azure — none of that applies to ShiruVox). Decision: adopt its *naming/layout pattern only* — plural module files (`routes.py`/`services.py`/`schemas.py`/`constants.py`/`enums.py`), `core/` split into subfolders (`config/`, `db/`, `logging/`, `security/`, `utils/`) — not its business modules or Okta/Azure integrations. Tasks 1-4 (already committed under the old flat-file layout) get reworked to match before Task 5 proceeds. See Task 4b below.

## Global Constraints

- DB is Postgres, local (`revamp_shiruvox.md` §0.1). No CouchDB, no remote DB.
- Every API response uses the `ApiResponse[T]` envelope (`module-architecture.md` invariant 7).
- Repository layer (once it exists, Phase 1+) never imports from `api.*`; service never touches the DB client directly (invariants 1–2) — not yet exercised in Phase 0 since there is no repository/service here, but `core/db/postgres/client.py`'s `DBClient.fetch(sql, params) -> (cols, rows)` contract is what Phase 1's first repository will depend on, so its signature is fixed now and must not change later.
- Route handlers use `def`, not `async def` (`backend_structure.txt`'s takeoff example: "route handlers, def not async def").
- Sort-column whitelisting and soft-delete (invariants 4–5) don't apply to Phase 0 — no listable/deletable resource exists yet.
- Frontend stack is React + Vite + Tailwind, not Next.js (`revamp_shiruvox.md` §1).
- Deployment is plain local dev — no Docker in Phase 0 (Docker is Phase 3, voice models only).
- Every route decorator has `summary=` and `description=` (`module-architecture.md` route.py rules).
- Lean code only — no auth enforcement, no user model, no login flow yet. Those are Phase 1. Building them now is scope creep.

---

## File Structure

```
ShiruVox/
├── backend/
│   ├── pyproject.toml
│   ├── .env.example
│   ├── main.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config/
│   │   │   ├── __init__.py
│   │   │   └── settings.py
│   │   ├── logging/
│   │   │   ├── __init__.py
│   │   │   └── logger.py
│   │   ├── security/
│   │   │   ├── __init__.py
│   │   │   └── jwt.py
│   │   ├── db/
│   │   │   ├── __init__.py
│   │   │   ├── postgres_pool.py
│   │   │   └── postgres/
│   │   │       ├── __init__.py
│   │   │       └── client.py
│   │   └── utils/
│   │       ├── __init__.py
│   │       └── api_status_mapping.py
│   ├── api/
│   │   ├── __init__.py
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── router.py
│   │       └── health/
│   │           ├── __init__.py
│   │           ├── response.py
│   │           └── routes.py
│   └── tests/
│       ├── __init__.py
│       ├── conftest.py
│       ├── core/
│       │   ├── test_settings.py
│       │   ├── test_logging.py
│       │   ├── test_api_status_mapping.py
│       │   ├── test_db.py
│       │   └── test_security.py
│       └── api/
│           └── test_health.py
├── frontend/
│   ├── package.json (generated by `npm create vite@latest`)
│   ├── .env.example
│   ├── src/
│   │   ├── main.tsx
│   │   ├── App.tsx
│   │   ├── index.css
│   │   ├── lib/
│   │   │   └── api.ts
│   │   ├── auth/
│   │   │   ├── AuthContext.tsx
│   │   │   └── ProtectedRoute.tsx
│   │   └── pages/
│   │       ├── Login.tsx
│   │       └── Home.tsx
│   └── src/__tests__/
│       └── ProtectedRoute.test.tsx
└── .gitignore
```

---

### Task 1: Repo init, backend scaffold, settings

> **Superseded by Task 4b:** this task's `backend/core/settings.py` was moved to `backend/core/config/settings.py` (import path `core.config`) during the mid-plan restructure. The code/tests below are historical record of what was originally built — do not re-execute this task's file paths as written if resuming this plan; jump to Task 4b's target layout instead.

**Files:**
- Create: `.gitignore`
- Create: `backend/pyproject.toml`
- Create: `backend/.env.example`
- Create: `backend/core/__init__.py` (empty)
- Create: `backend/core/settings.py`
- Test: `backend/tests/core/test_settings.py`
- Test: `backend/tests/__init__.py`, `backend/tests/core/__init__.py` (empty, make packages importable)

**Interfaces:**
- Produces: `get_settings() -> Settings` (cached singleton), with fields `database_url: str`, `jwt_secret: str`, `jwt_algorithm: str`, `jwt_expire_minutes: int`, `api_v1_prefix: str`, `cors_origins: list[str]`. Every later task imports this.

- [ ] **Step 1: Init git repo and .gitignore**

```bash
git init
```

`.gitignore`:
```
__pycache__/
*.pyc
.env
.venv/
node_modules/
dist/
.pytest_cache/
```

- [ ] **Step 2: Write backend dependency manifest**

`backend/pyproject.toml`:
```toml
[project]
name = "shiruvox-backend"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.30",
    "pydantic>=2.8",
    "pydantic-settings>=2.4",
    "psycopg[binary]>=3.2",
    "psycopg-pool>=3.2",
    "pyjwt>=2.9",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.3",
    "httpx>=0.27",
]

[tool.pytest.ini_options]
pythonpath = ["."]
```

- [ ] **Step 3: Write the failing test for settings**

`backend/tests/core/test_settings.py`:
```python
import os

from core.settings import get_settings


def test_settings_loads_database_url_from_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    get_settings.cache_clear()

    settings = get_settings()

    assert settings.database_url == "postgresql://user:pass@localhost:5432/shiruvox"
    assert settings.jwt_algorithm == "HS256"
    assert settings.api_v1_prefix == "/api/v1"


def test_settings_is_cached(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    get_settings.cache_clear()

    assert get_settings() is get_settings()
```

- [ ] **Step 2: Run test to verify it fails**

Run (from `backend/`): `pip install -e ".[dev]" && pytest tests/core/test_settings.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'core'` (or `core.settings`).

- [ ] **Step 3: Write minimal implementation**

`backend/core/settings.py`:
```python
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

`backend/.env.example`:
```
DATABASE_URL=postgresql://shiruvox:shiruvox@localhost:5432/shiruvox
JWT_SECRET=change-me
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=60
API_V1_PREFIX=/api/v1
CORS_ORIGINS=["http://localhost:5173"]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/core/test_settings.py -v`
Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add .gitignore backend/pyproject.toml backend/.env.example backend/core/__init__.py backend/core/settings.py backend/tests/__init__.py backend/tests/core/__init__.py backend/tests/core/test_settings.py
git commit -m "feat(backend): add settings module with cached env config"
```

---

### Task 2: Logging helper

> **Superseded by Task 4b:** this task's stdlib-`logging`-based `backend/core/logging.py` was replaced by a Loguru-based `backend/core/logging/logger.py` package (import path `core.logging`, unchanged) during the mid-plan restructure. The code/tests below are historical record — do not re-execute this task's implementation as written; jump to Task 4b's Loguru version instead.

**Files:**
- Create: `backend/core/logging.py`
- Test: `backend/tests/core/test_logging.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `get_logger(name: str) -> logging.Logger`. Every module that logs imports this (per `module-architecture.md` Key Utilities table).

- [ ] **Step 1: Write the failing test**

`backend/tests/core/test_logging.py`:
```python
import logging

from core.logging import get_logger


def test_get_logger_returns_named_logger():
    logger = get_logger("shiruvox.test")

    assert logger.name == "shiruvox.test"
    assert logger.level == logging.INFO


def test_get_logger_does_not_duplicate_handlers():
    logger_a = get_logger("shiruvox.dup")
    logger_b = get_logger("shiruvox.dup")

    assert len(logger_b.handlers) == 1
    assert logger_a is logger_b
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/core/test_logging.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'core.logging'`.

- [ ] **Step 3: Write minimal implementation**

`backend/core/logging.py`:
```python
import logging


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/core/test_logging.py -v`
Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/core/logging.py backend/tests/core/test_logging.py
git commit -m "feat(backend): add get_logger helper"
```

---

### Task 3: Response envelope (`ApiResponse[T]`)

**Files:**
- Create: `backend/core/utils/__init__.py` (empty)
- Create: `backend/core/utils/api_status_mapping.py`
- Test: `backend/tests/core/test_api_status_mapping.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `ApiResponse[T]` (pydantic generic model with `success: bool`, `message: str`, `data: Optional[T]`), `ok(data=None, message="OK") -> ApiResponse`, `created(data=None, message="Created") -> ApiResponse`, `no_content(message="Deleted") -> ApiResponse`, `not_found(message: str) -> HTTPException` (404), `bad_request(message: str) -> HTTPException` (400). Every route module in every later phase imports these exact names, per `module-architecture.md`'s Key Utilities table.

- [ ] **Step 1: Write the failing test**

`backend/tests/core/test_api_status_mapping.py`:
```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/core/test_api_status_mapping.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'core.utils'`.

- [ ] **Step 3: Write minimal implementation**

`backend/core/utils/api_status_mapping.py`:
```python
from typing import Generic, Optional, TypeVar

from fastapi import HTTPException, status
from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    success: bool
    message: str
    data: Optional[T] = None


def ok(data: object = None, message: str = "OK") -> ApiResponse:
    return ApiResponse(success=True, message=message, data=data)


def created(data: object = None, message: str = "Created") -> ApiResponse:
    return ApiResponse(success=True, message=message, data=data)


def no_content(message: str = "Deleted") -> ApiResponse:
    return ApiResponse(success=True, message=message, data=None)


def not_found(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message)


def bad_request(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/core/test_api_status_mapping.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/core/utils/__init__.py backend/core/utils/api_status_mapping.py backend/tests/core/test_api_status_mapping.py
git commit -m "feat(backend): add ApiResponse envelope and status helpers"
```

---

### Task 4: JWT security helper

> **Superseded by Task 4b:** this task's `backend/core/security.py` was moved to `backend/core/security/jwt.py` (import path `core.security`, unchanged) during the mid-plan restructure. The code/tests below are historical record — do not re-execute this task's file paths as written; jump to Task 4b's target layout instead.

**Files:**
- Create: `backend/core/security.py`
- Test: `backend/tests/core/test_security.py`

**Interfaces:**
- Consumes: `get_settings()` from Task 1.
- Produces: `create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str`, `decode_access_token(token: str) -> Optional[dict]`. Phase 1's `app/auth/service.py` calls both by these exact names.

- [ ] **Step 1: Write the failing test**

`backend/tests/core/test_security.py`:
```python
from datetime import timedelta

from core.security import create_access_token, decode_access_token


def test_create_and_decode_round_trip(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.settings import get_settings
    get_settings.cache_clear()

    token = create_access_token({"sub": "user-123"})
    payload = decode_access_token(token)

    assert payload["sub"] == "user-123"


def test_decode_rejects_tampered_token(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.settings import get_settings
    get_settings.cache_clear()

    token = create_access_token({"sub": "user-123"})
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")

    assert decode_access_token(tampered) is None


def test_decode_rejects_expired_token(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.settings import get_settings
    get_settings.cache_clear()

    token = create_access_token({"sub": "user-123"}, expires_delta=timedelta(seconds=-1))

    assert decode_access_token(token) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/core/test_security.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'core.security'`.

- [ ] **Step 3: Write minimal implementation**

`backend/core/security.py`:
```python
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt

from core.settings import get_settings


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    settings = get_settings()
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=settings.jwt_expire_minutes))
    to_encode["exp"] = expire
    return jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> Optional[dict]:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/core/test_security.py -v`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/core/security.py backend/tests/core/test_security.py
git commit -m "feat(backend): add JWT create/decode helpers"
```

---

### Task 4b: Restructure `core/` to `backend_structure.txt` convention

**Why this task exists:** mid-Phase-0, the user supplied `backend_structure.txt`, a reference layout (from an unrelated project) whose *naming/layout pattern* — plural module files, `core/` split into subfolders — is now the binding convention for ShiruVox, superseding module-architecture.md's flat `core/settings.py`/`core/logging.py`/`core/security.py` naming (see the plan header's "2026-09-16 restructure ruling"). This task moves Tasks 1, 2, and 4's already-committed output into the new layout before Task 5 adds anything new to `core/`. Task 3's `core/utils/api_status_mapping.py` already matches the new convention — untouched.

**Files:**
- Move: `backend/core/settings.py` → `backend/core/config/settings.py`
- Create: `backend/core/config/__init__.py`
- Move: `backend/core/logging.py` → `backend/core/logging/logger.py` (rewritten to use Loguru, per `backend_structure.txt`'s "Loguru setup")
- Create: `backend/core/logging/__init__.py`
- Move: `backend/core/security.py` → `backend/core/security/jwt.py`
- Create: `backend/core/security/__init__.py`
- Modify: `backend/pyproject.toml` (add `loguru` dependency)
- Modify: `backend/tests/core/test_settings.py`, `backend/tests/core/test_security.py` (import path only — logic unchanged)
- Rewrite: `backend/tests/core/test_logging.py` (Loguru has no per-call `.level`/`.handlers` attributes like stdlib `logging` — the test now verifies behavior: a bound logger emits messages tagged with its name, and re-calling `get_logger` doesn't add duplicate sinks)

**Interfaces:**
- Consumes: nothing new.
- Produces (replacing Task 1/2/4's originals — same names, new import paths): `from core.config import get_settings` (was `from core.settings import get_settings`); `from core.logging import get_logger` (was `from core.logging import get_logger` — same import path, now a package not a module, transparent to callers); `from core.security import create_access_token, decode_access_token` (was `from core.security import ...` — same import path, now a package). Every future task in this plan (Task 5 on) uses these import paths.

- [ ] **Step 1: Move settings into `core/config/`**

```bash
mkdir -p backend/core/config
git mv backend/core/settings.py backend/core/config/settings.py
```

`backend/core/config/__init__.py`:
```python
from core.config.settings import Settings, get_settings

__all__ = ["Settings", "get_settings"]
```

- [ ] **Step 2: Update settings test's import**

In `backend/tests/core/test_settings.py`, change the import line:
```python
from core.config import get_settings
```
(was `from core.settings import get_settings`). No other change — same test bodies, same assertions.

- [ ] **Step 3: Run settings test to confirm the move didn't break it**

Run (from `backend/`): `pytest tests/core/test_settings.py -v`
Expected: 2 passed.

- [ ] **Step 4: Add Loguru dependency**

In `backend/pyproject.toml`, add `"loguru>=0.7"` to the `dependencies` list (alongside `fastapi`, `uvicorn`, etc). Then:
```bash
pip install -e ".[dev]"
```

- [ ] **Step 5: Move logging into `core/logging/`, rewritten for Loguru**

```bash
mkdir -p backend/core/logging
git rm backend/core/logging.py
```

`backend/core/logging/logger.py`:
```python
import sys
from typing import Any

from loguru import logger as _logger

_configured = False


def _configure_once() -> None:
    global _configured
    if _configured:
        return
    _logger.remove()
    _logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> <level>{level}</level> {extra[name]}: {message}",
    )
    _configured = True


def get_logger(name: str) -> Any:
    _configure_once()
    return _logger.bind(name=name)
```

`backend/core/logging/__init__.py`:
```python
from core.logging.logger import get_logger

__all__ = ["get_logger"]
```

- [ ] **Step 6: Rewrite the logging test for Loguru's behavior**

`backend/tests/core/test_logging.py`:
```python
from core.logging import get_logger
from core.logging.logger import _logger


def test_get_logger_emits_messages_tagged_with_name():
    captured = []
    sink_id = _logger.add(lambda message: captured.append(message.record), format="{message}")

    logger = get_logger("shiruvox.test")
    logger.info("hello")

    _logger.remove(sink_id)
    assert any(r["extra"].get("name") == "shiruvox.test" and r["message"] == "hello" for r in captured)


def test_get_logger_does_not_duplicate_output():
    captured = []
    sink_id = _logger.add(lambda message: captured.append(message.record), format="{message}")

    get_logger("a")
    get_logger("b")
    get_logger("c").info("once")

    _logger.remove(sink_id)
    matches = [r for r in captured if r["message"] == "once"]
    assert len(matches) == 1
```

This tests observable behavior only (repeated `get_logger` calls don't cause one log call to fan out across duplicate sinks) — no reliance on Loguru's private internals.

- [ ] **Step 7: Run logging test**

Run: `pytest tests/core/test_logging.py -v`
Expected: 2 passed.

- [ ] **Step 8: Move security into `core/security/`**

```bash
mkdir -p backend/core/security
git mv backend/core/security.py backend/core/security/jwt.py
```

`backend/core/security/__init__.py`:
```python
from core.security.jwt import create_access_token, decode_access_token

__all__ = ["create_access_token", "decode_access_token"]
```

In `backend/core/security/jwt.py`, update the internal import:
```python
from core.config import get_settings
```
(was `from core.settings import get_settings`). No other change to this file's logic.

In `backend/tests/core/test_security.py`, change every `from core.settings import get_settings` to `from core.config import get_settings`, and the top-level `from core.security import create_access_token, decode_access_token` import stays as-is (same path, now resolves to the package).

- [ ] **Step 9: Run security test**

Run: `pytest tests/core/test_security.py -v`
Expected: 3 passed.

- [ ] **Step 10: Run the full backend suite**

Run: `pytest -v`
Expected: all tests from Tasks 1-4b pass (settings 2, logging 2, api_status_mapping 5, security 3 = 12 passed).

- [ ] **Step 11: Commit**

```bash
git add backend/core backend/tests/core backend/pyproject.toml
git commit -m "refactor(backend): restructure core/ into config/logging/security packages per backend_structure.txt, switch logging to Loguru"
```

---

### Task 5: Postgres DB client

**Precondition:** a local Postgres instance reachable at the `DATABASE_URL` you'll put in `backend/.env`, with an empty `shiruvox` database created (`createdb shiruvox` or equivalent). This task's test hits real Postgres — it is what proves the Phase 1 repository contract works, not a mock.

**Files:**
- Create: `backend/core/db/__init__.py`
- Create: `backend/core/db/postgres_pool.py`
- Create: `backend/core/db/postgres/__init__.py`
- Create: `backend/core/db/postgres/client.py`
- Test: `backend/tests/core/test_db.py`

**Interfaces:**
- Consumes: `get_settings()` from `core.config` (Task 4b).
- Produces: `DBClient.fetch(sql: str, params: list | tuple | None = None) -> tuple[list[str], list[tuple]]`, `DBClient.execute(sql, params=None) -> None`, `get_db_client() -> DBClient` (FastAPI dependency), all importable as `from core.db import DBClient, get_db_client`. This exact `fetch` signature and return shape is what every `repository.py` from Phase 1 onward is written against — per `module-architecture.md`'s fetch pattern (`cols, rows = client.fetch(sql, params)`). Do not change it later without updating every repository built on it.

- [ ] **Step 1: Write `.env` from the example**

```bash
cp backend/.env.example backend/.env
```
Edit `backend/.env`'s `DATABASE_URL` to match your local Postgres credentials/database name.

- [ ] **Step 2: Write the failing test**

`backend/tests/core/test_db.py`:
```python
from core.db import get_db_client


def test_fetch_returns_columns_and_rows():
    client = get_db_client()

    cols, rows = client.fetch("SELECT 1 AS one, 'x' AS letter")

    assert cols == ["one", "letter"]
    assert rows == [(1, "x")]


def test_execute_runs_ddl_and_dml():
    client = get_db_client()

    client.execute("CREATE TABLE IF NOT EXISTS phase0_smoke_test (id INT)")
    client.execute("INSERT INTO phase0_smoke_test (id) VALUES (%s)", [42])
    cols, rows = client.fetch("SELECT id FROM phase0_smoke_test")
    client.execute("DROP TABLE phase0_smoke_test")

    assert cols == ["id"]
    assert (42,) in rows
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/core/test_db.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'core.db'`.

- [ ] **Step 4: Write minimal implementation**

`backend/core/db/postgres_pool.py`:
```python
from psycopg_pool import ConnectionPool

from core.config import get_settings

_pool: ConnectionPool | None = None


def get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(conninfo=get_settings().database_url, min_size=1, max_size=10, open=True)
    return _pool
```

`backend/core/db/postgres/client.py`:
```python
from core.db.postgres_pool import get_pool


class DBClient:
    def __init__(self, pool) -> None:
        self._pool = pool

    def fetch(self, sql: str, params: list | tuple | None = None) -> tuple[list[str], list[tuple]]:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                cols = [desc[0] for desc in cur.description] if cur.description else []
                rows = cur.fetchall()
                return cols, rows

    def execute(self, sql: str, params: list | tuple | None = None) -> None:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                try:
                    cur.execute(sql, params)
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise


def get_db_client() -> DBClient:
    return DBClient(get_pool())
```

`backend/core/db/postgres/__init__.py`:
```python
from core.db.postgres.client import DBClient, get_db_client

__all__ = ["DBClient", "get_db_client"]
```

`backend/core/db/__init__.py`:
```python
from core.db.postgres import DBClient, get_db_client

__all__ = ["DBClient", "get_db_client"]
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/core/test_db.py -v`
Expected: 2 passed. (If it fails with a connection error, Postgres isn't reachable at `DATABASE_URL` — fix the precondition, don't change the code.)

- [ ] **Step 6: Commit**

```bash
git add backend/core/db backend/tests/core/test_db.py
git commit -m "feat(backend): add Postgres DBClient with fetch/execute contract"
```

---

### Task 6: `/health` route + router aggregator + app entrypoint

**Files:**
- Create: `backend/api/__init__.py` (empty)
- Create: `backend/api/v1/__init__.py` (empty)
- Create: `backend/api/v1/router.py`
- Create: `backend/api/v1/health/__init__.py` (empty)
- Create: `backend/api/v1/health/response.py`
- Create: `backend/api/v1/health/routes.py`
- Create: `backend/main.py`
- Test: `backend/tests/api/__init__.py` (empty), `backend/tests/api/test_health.py`

**Interfaces:**
- Consumes: `ApiResponse`, `ok` (Task 3); `get_settings` from `core.config` (Task 4b). Route handler uses `def`, not `async def`, per `backend_structure.txt`'s convention.
- Produces: `app` (FastAPI instance in `main.py`) — this is what `uvicorn main:app` boots and what Phase 1's first feature router mounts alongside.

- [ ] **Step 1: Write the failing test**

`backend/tests/api/test_health.py`:
```python
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_health_returns_200_with_envelope():
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["status"] == "ok"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/api/test_health.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'main'`.

- [ ] **Step 3: Write minimal implementation**

`backend/api/v1/health/response.py`:
```python
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str

    model_config = {"from_attributes": True}
```

`backend/api/v1/health/routes.py`:
```python
from fastapi import APIRouter

from api.v1.health.response import HealthResponse
from core.utils.api_status_mapping import ApiResponse, ok

router = APIRouter(tags=["Health"])


@router.get(
    "",
    response_model=ApiResponse[HealthResponse],
    summary="Health check",
    description="Returns service status. Used by deploy/monitoring checks and local smoke tests.",
)
def get_health():
    return ok(HealthResponse(status="ok"), message="Service healthy.")
```

`backend/api/v1/router.py`:
```python
from fastapi import APIRouter

from api.v1.health.routes import router as health_router

api_router = APIRouter()
api_router.include_router(health_router, prefix="/health")
```

`backend/main.py`:
```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.v1.router import api_router
from core.config import get_settings

settings = get_settings()

app = FastAPI(title="ShiruVox")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_v1_prefix)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/api/test_health.py -v`
Expected: 1 passed.

- [ ] **Step 5: Run the full backend test suite**

Run: `pytest -v`
Expected: all tests from Tasks 1-6 pass.

- [ ] **Step 6: Boot the server manually**

Run: `uvicorn main:app --reload`
Then in another shell: `curl http://localhost:8000/api/v1/health`
Expected: `{"success":true,"message":"Service healthy.","data":{"status":"ok"}}`

- [ ] **Step 7: Commit**

```bash
git add backend/api backend/main.py backend/tests/api
git commit -m "feat(backend): add health route, v1 router, and app entrypoint"
```

---

### Task 7: Frontend scaffold (Vite + React + TS + Tailwind)

**Files:**
- Create: `frontend/` (via `npm create vite@latest`)
- Create: `frontend/tailwind.config.js`, `frontend/postcss.config.js`
- Modify: `frontend/src/index.css`
- Modify: `frontend/src/main.tsx`

**Interfaces:**
- Produces: a Vite dev server on port 5173 with Tailwind classes working. Task 8 builds routing/auth on top of this.

- [ ] **Step 1: Scaffold with Vite**

Run (from repo root):
```bash
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install
npm install -D tailwindcss postcss autoprefixer
npx tailwindcss init -p
npm install react-router-dom
npm install -D vitest @testing-library/react @testing-library/jest-dom jsdom
```

- [ ] **Step 2: Configure Tailwind**

`frontend/tailwind.config.js`:
```js
/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: { extend: {} },
  plugins: [],
};
```

`frontend/src/index.css` (replace generated content):
```css
@tailwind base;
@tailwind components;
@tailwind utilities;
```

- [ ] **Step 3: Verify Tailwind renders**

Replace `frontend/src/App.tsx` temporarily is not needed yet — Task 8 replaces it. For now just confirm the dev server boots.

Run: `npm run dev`
Expected: Vite prints a local URL (e.g. `http://localhost:5173/`); visiting it shows the default Vite+React starter page with no console errors.

- [ ] **Step 4: Commit**

```bash
git add frontend/package.json frontend/package-lock.json frontend/tailwind.config.js frontend/postcss.config.js frontend/src/index.css frontend/vite.config.ts frontend/tsconfig*.json frontend/index.html frontend/src/main.tsx frontend/src/App.tsx frontend/src/vite-env.d.ts frontend/.gitignore
git commit -m "chore(frontend): scaffold Vite + React + TS + Tailwind"
```

---

### Task 8: Auth-gated shell (ProtectedRoute, AuthContext, Login/Home pages)

**Files:**
- Create: `frontend/src/auth/AuthContext.tsx`
- Create: `frontend/src/auth/ProtectedRoute.tsx`
- Create: `frontend/src/pages/Login.tsx`
- Create: `frontend/src/pages/Home.tsx`
- Modify: `frontend/src/App.tsx`
- Test: `frontend/src/__tests__/ProtectedRoute.test.tsx`
- Modify: `frontend/vite.config.ts` (add vitest config)
- Create: `frontend/src/setupTests.ts`

**Interfaces:**
- Consumes: nothing external yet (no backend call — Phase 1's `app/auth/` login endpoint is what `AuthContext.login()` will call).
- Produces: `useAuth()` hook exposing `{ token, login(token), logout() }`; `<ProtectedRoute>` that redirects to `/login` when `token` is null. Phase 1 wires `login()` to a real POST `/api/v1/auth/login` call — the function signature (`login(token: string): void`) stays the same, only its caller changes.

- [ ] **Step 1: Write the failing test**

`frontend/src/__tests__/ProtectedRoute.test.tsx`:
```tsx
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, beforeEach } from "vitest";

import { AuthProvider } from "../auth/AuthContext";
import { ProtectedRoute } from "../auth/ProtectedRoute";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<div>Login Page</div>} />
          <Route
            path="/home"
            element={
              <ProtectedRoute>
                <div>Home Page</div>
              </ProtectedRoute>
            }
          />
        </Routes>
      </AuthProvider>
    </MemoryRouter>
  );
}

describe("ProtectedRoute", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("redirects to /login when there is no token", () => {
    renderAt("/home");

    expect(screen.getByText("Login Page")).toBeInTheDocument();
  });

  it("renders children when a token is present", () => {
    localStorage.setItem("shiruvox_token", "fake-token");

    renderAt("/home");

    expect(screen.getByText("Home Page")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Configure Vitest**

`frontend/src/setupTests.ts`:
```ts
import "@testing-library/jest-dom";
```

Add to `frontend/vite.config.ts`:
```ts
/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    setupFiles: "./src/setupTests.ts",
  },
});
```

Add to `frontend/package.json` `scripts`: `"test": "vitest run"`.

- [ ] **Step 3: Run test to verify it fails**

Run: `npm run test`
Expected: FAIL — `Cannot find module '../auth/AuthContext'`.

- [ ] **Step 4: Write minimal implementation**

`frontend/src/auth/AuthContext.tsx`:
```tsx
import { createContext, useContext, useState, type ReactNode } from "react";

const TOKEN_KEY = "shiruvox_token";

type AuthContextValue = {
  token: string | null;
  login: (token: string) => void;
  logout: () => void;
};

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY));

  function login(newToken: string) {
    localStorage.setItem(TOKEN_KEY, newToken);
    setToken(newToken);
  }

  function logout() {
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
  }

  return <AuthContext.Provider value={{ token, login, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
```

`frontend/src/auth/ProtectedRoute.tsx`:
```tsx
import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";

import { useAuth } from "./AuthContext";

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { token } = useAuth();
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}
```

`frontend/src/pages/Login.tsx`:
```tsx
export function Login() {
  return (
    <div className="flex min-h-screen items-center justify-center">
      <h1 className="text-2xl font-semibold">ShiruVox — Login</h1>
    </div>
  );
}
```

`frontend/src/pages/Home.tsx`:
```tsx
export function Home() {
  return (
    <div className="p-6">
      <h1 className="text-2xl font-semibold">ShiruVox</h1>
    </div>
  );
}
```

`frontend/src/App.tsx`:
```tsx
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AuthProvider } from "./auth/AuthContext";
import { ProtectedRoute } from "./auth/ProtectedRoute";
import { Home } from "./pages/Home";
import { Login } from "./pages/Login";

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route
            path="/home"
            element={
              <ProtectedRoute>
                <Home />
              </ProtectedRoute>
            }
          />
          <Route path="*" element={<Navigate to="/home" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
```

- [ ] **Step 5: Run test to verify it passes**

Run: `npm run test`
Expected: 2 passed.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/auth frontend/src/pages frontend/src/App.tsx frontend/src/__tests__ frontend/src/setupTests.ts frontend/vite.config.ts frontend/package.json
git commit -m "feat(frontend): add auth-gated shell (AuthContext, ProtectedRoute, Login/Home)"
```

---

### Task 9: Frontend-to-backend health check wire-up

**Files:**
- Create: `frontend/src/lib/api.ts`
- Modify: `frontend/src/pages/Home.tsx`
- Test: `frontend/src/__tests__/Home.test.tsx`

**Interfaces:**
- Consumes: backend `GET /api/v1/health` from Task 6 (envelope shape `{ success, message, data: { status } }`).
- Produces: `checkHealth(): Promise<{ success: boolean; data: { status: string } }>` — this is the pattern every later frontend feature call follows (base URL + fetch + typed JSON).

- [ ] **Step 1: Write the failing test**

`frontend/src/__tests__/Home.test.tsx`:
```tsx
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { Home } from "../pages/Home";

describe("Home", () => {
  it("shows backend status once the health check resolves", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ success: true, message: "Service healthy.", data: { status: "ok" } }),
      })
    );

    render(
      <MemoryRouter>
        <Home />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText(/backend status: ok/i)).toBeInTheDocument());
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm run test`
Expected: FAIL — `Cannot find module '../lib/api'` (once `Home.tsx` is updated to import it) or the "backend status" text is missing.

- [ ] **Step 3: Write minimal implementation**

`frontend/src/lib/api.ts`:
```ts
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

type HealthResponse = {
  success: boolean;
  message: string;
  data: { status: string };
};

export async function checkHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE_URL}/health`);
  return res.json();
}
```

`frontend/src/pages/Home.tsx`:
```tsx
import { useEffect, useState } from "react";

import { checkHealth } from "../lib/api";

export function Home() {
  const [status, setStatus] = useState<string>("checking...");

  useEffect(() => {
    checkHealth()
      .then((res) => setStatus(res.data.status))
      .catch(() => setStatus("unreachable"));
  }, []);

  return (
    <div className="p-6">
      <h1 className="text-2xl font-semibold">ShiruVox</h1>
      <p className="mt-2 text-gray-600">Backend status: {status}</p>
    </div>
  );
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `npm run test`
Expected: 3 passed (this test + Task 8's 2).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib frontend/src/pages/Home.tsx frontend/src/__tests__/Home.test.tsx
git commit -m "feat(frontend): wire Home page to backend health check"
```

---

### Task 10: Full-stack manual verification

**Files:** none created — verification only.

- [ ] **Step 1: Boot backend**

```bash
cd backend && uvicorn main:app --reload
```

- [ ] **Step 2: Boot frontend**

```bash
cd frontend && npm run dev
```

- [ ] **Step 3: Manual check**

Open `http://localhost:5173/home` in a browser. Expected: page shows "Backend status: ok" (proves CORS is configured correctly and the envelope round-trips end to end — the exact check `revamp_shiruvox.md`'s Phase 0 "Verify:" line calls for).

Open `http://localhost:5173/` with `localStorage` cleared (private window). Expected: redirected to `/login`, showing "ShiruVox — Login".

- [ ] **Step 4: Run both full test suites one more time**

```bash
cd backend && pytest -v
cd frontend && npm run test
```
Expected: all green.

- [ ] **Step 5: Commit anything outstanding**

```bash
git status
```
If clean, Phase 0 is done — nothing to commit. If not, `git add` the remainder and commit with a message describing what it is.

---

## Self-Review Notes

- **Spec coverage:** Phase 0's three bullets in `revamp_shiruvox.md` — backend skeleton (settings/DB/JWT + router mount + main.py), frontend skeleton (React+Vite+Tailwind auth-gated shell), verify (backend boots, frontend boots, health check 200 through both) — map to Tasks 1–6 (backend), 7–8 (frontend shell), 9–10 (wired verification), respectively. No gaps.
- **Placeholder scan:** no TBD/TODO markers; every code step is complete, runnable code.
- **Type/signature consistency:** `DBClient.fetch` signature in Task 5 matches the `module-architecture.md` fetch pattern verbatim (`cols, rows = client.fetch(sql, params)`) and is referenced identically in Global Constraints. `get_settings`, `get_logger`, `ApiResponse`/`ok`/`created`/`no_content`/`not_found`/`bad_request`, `create_access_token`/`decode_access_token`, `get_db_client` — every name introduced in one task is used identically wherever a later task references it.
- **Scope check:** Task 4 (JWT helper) and Task 8 (auth-gated shell) deliberately stop short of a real login flow — no `app/auth/` module, no password hashing, no user table. That's Phase 1. Building it now would violate the plan's own Global Constraints and the spec's phase boundaries.
- **2026-09-16 addendum:** Task 4b inserted mid-plan to restructure `core/` per `backend_structure.txt` (see plan header ruling). Tasks 5/6's file paths and import lines were updated in place to `core.config`/`core.db`/`core.security` (packages) rather than left pointing at the pre-restructure flat files — re-checked for consistency after the edit. Task 4b's Step 6 test rewrite avoids Loguru's private `_core` internals (a phantom-API risk caught during drafting) in favor of asserting observable sink behavior.
