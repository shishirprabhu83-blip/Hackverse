from __future__ import annotations

from typing import Dict, Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app import models as _models  # noqa: F401
from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def auth_headers(client: TestClient) -> Dict[str, str]:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "detective@example.com",
            "username": "logic_detective",
            "password": "StrongPassword123!",
            "full_name": "Logic Detective",
        },
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


FULL_ADDER_JSON = {
    "inputs": ["A", "B", "Cin"],
    "outputs": ["Sum", "Cout"],
    "gates": [
        {"id": "G1", "type": "XOR", "inputs": ["A", "B"], "output": "S1"},
        {"id": "G2", "type": "XOR", "inputs": ["S1", "Cin"], "output": "Sum"},
        {"id": "G3", "type": "AND", "inputs": ["A", "B"], "output": "C1"},
        {"id": "G4", "type": "AND", "inputs": ["S1", "Cin"], "output": "C2"},
        {"id": "G5", "type": "OR", "inputs": ["C1", "C2"], "output": "Cout"},
    ],
}
