import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, StaticPool
from sqlalchemy.orm import sessionmaker

from Student_api.main import app
from Student_api.database import Base, get_db
from Student_api.auth import get_current_user


# Use an in-memory SQLite database for isolated and fast tests.
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    # StaticPool is required for in-memory SQLite to share the connection
    # across different dependencies within the same test.
    poolclass=StaticPool,
    connect_args={"check_same_thread": False},
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    """Fixture to create and tear down the database once per test session."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def db_session():
    """
    Fixture to provide a clean, transaction-isolated database session for each test.
    This ensures that any data modifications are rolled back after the test,
    preventing tests from interfering with each other.
    """
    connection = engine.connect()
    transaction = connection.begin()
    db = TestingSessionLocal(bind=connection)
    try:
        yield db
    finally:
        db.close()
        transaction.rollback()
        connection.close()

@pytest.fixture(scope="function")
def client(db_session):
    """Fixture to provide a TestClient with the database dependency overridden."""
    def override_get_db():
        yield db_session
    
    def override_get_current_user():
        return {"username": "testuser"}

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    yield TestClient(app)
    del app.dependency_overrides[get_db]
    del app.dependency_overrides[get_current_user]


def test_read_schools_endpoint(client: TestClient):
    """A placeholder test to ensure the /schools/ endpoint is reachable."""
    response = client.get("/schools/")
    assert response.status_code == 200
    assert response.json() == []

def test_create_school(client: TestClient):
    """Test creating a new school."""
    response = client.post("/schools/", json={"name": "Test School", "location": "Test Location"})
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Test School"
    assert data["location"] == "Test Location"
    assert "id" in data

def test_create_school_duplicate_name(client: TestClient):
    """Test creating a school with a duplicate name."""
    client.post("/schools/", json={"name": "Test School", "location": "Test Location"})
    response = client.post("/schools/", json={"name": "Test School", "location": "Another Location"})
    assert response.status_code == 400
    assert response.json() == {"detail": "School name already exists"}

def test_get_school(client: TestClient):
    """Test retrieving a school by ID."""
    response = client.post("/schools/", json={"name": "Test School", "location": "Test Location"})
    school_id = response.json()["id"]
    response = client.get(f"/schools/{school_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Test School"
    assert data["location"] == "Test Location"

def test_get_school_not_found(client: TestClient):
    """Test retrieving a non-existent school."""
    response = client.get("/schools/999")
    assert response.status_code == 404
    assert response.json() == {"detail": "School not found"}

def test_update_school(client: TestClient):
    """Test updating a school."""
    response = client.post("/schools/", json={"name": "Test School", "location": "Test Location"})
    school_id = response.json()["id"]
    response = client.put(f"/schools/{school_id}", json={"name": "Updated School"})
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Updated School"
    assert data["location"] == "Test Location"

def test_update_school_not_found(client: TestClient):
    """Test updating a non-existent school."""
    response = client.put("/schools/999", json={"name": "Updated School"})
    assert response.status_code == 404
    assert response.json() == {"detail": "School not found"}

def test_update_school_duplicate_name(client: TestClient):
    """Test updating a school to have a duplicate name."""
    client.post("/schools/", json={"name": "Test School", "location": "Test Location"})
    response = client.post("/schools/", json={"name": "Another School", "location": "Another Location"})
    school_id = response.json()["id"]
    response = client.put(f"/schools/{school_id}", json={"name": "Test School"})
    assert response.status_code == 400
    assert response.json() == {"detail": "School name already exists"}

def test_delete_school(client: TestClient):
    """Test deleting a school."""
    response = client.post("/schools/", json={"name": "Test School", "location": "Test Location"})
    school_id = response.json()["id"]
    response = client.delete(f"/schools/{school_id}")
    assert response.status_code == 204
    response = client.get(f"/schools/{school_id}")
    assert response.status_code == 404

def test_delete_school_not_found(client: TestClient):
    """Test deleting a non-existent school."""
    response = client.delete("/schools/999")
    assert response.status_code == 404
    assert response.json() == {"detail": "School not found"}

def test_search_schools_by_name(client: TestClient):
    """Test searching for schools by name."""
    client.post("/schools/", json={"name": "Test School", "location": "Test Location"})
    client.post("/schools/", json={"name": "Another School", "location": "Another Location"})
    response = client.get("/schools/search?name=Test")
    assert response.status_code == 200
    data = response.json()
    assert data["total_items"] == 1
    assert data["data"][0]["name"] == "Test School"

def test_search_schools_by_location(client: TestClient):
    """Test searching for schools by location."""
    client.post("/schools/", json={"name": "Test School", "location": "Test Location"})
    client.post("/schools/", json={"name": "Another School", "location": "Another Location"})
    response = client.get("/schools/search?location=Test")
    assert response.status_code == 200
    data = response.json()
    assert data["total_items"] == 1
    assert data["data"][0]["name"] == "Test School"

def test_search_schools_no_criteria(client: TestClient):
    """Test searching for schools with no criteria."""
    response = client.get("/schools/search")
    assert response.status_code == 400
    assert response.json() == {"detail": "Require at least one search parameter"}
