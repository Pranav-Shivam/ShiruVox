import os

import pytest


def pytest_configure(config):
    """Set up environment variables before pytest collection."""
    os.environ["DATABASE_URL"] = "postgresql://user:pass@localhost:5432/shiruvox_test"
    os.environ["JWT_SECRET"] = "test-secret-key-do-not-use-in-production"
