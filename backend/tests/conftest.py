import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Point tests to an isolated temporary directory before importing app
_TMP_DIR = tempfile.mkdtemp(prefix="adwise_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP_DIR) / 'test_adwise.db'}"
os.environ["UPLOAD_STORAGE_DIR"] = str(Path(_TMP_DIR) / "uploads")
os.environ["MODEL_STORAGE_DIR"] = str(Path(_TMP_DIR) / "models")
os.environ["SECRET_KEY"] = "test-secret-key-at-least-32-characters-long"
os.environ["MLFLOW_ENABLED"] = "false"

from app.core.config import get_settings  # noqa: E402
get_settings.cache_clear()

from app.core.database import Base, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    init_db()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
