from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health() -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_sqlite_path_is_anchored_to_api_dir() -> None:
    from app.core.config import API_DIR, Settings

    s = Settings(database_url="sqlite:///./ringlog.db")
    assert s.database_url == f"sqlite:///{API_DIR / 'ringlog.db'}"
    assert Settings(database_url="sqlite:////tmp/x.db").database_url == "sqlite:////tmp/x.db"
