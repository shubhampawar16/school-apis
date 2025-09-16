import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, StaticPool
from sqlalchemy.orm import sessionmaker

from Student_api.main import app
from Student_api.database import Base, get_db
from Student_api.auth import get_current_user
from Student_api.models import School, Student

# Use an in-memory SQLite database for isolated and fast tests.
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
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


@pytest.fixture
def test_school(db_session):
    school = School(name="Test School", location="Test Location")
    db_session.add(school)
    db_session.commit()
    db_session.refresh(school)
    return school


def test_create_student(client: TestClient, test_school):
    """Test creating a new student."""
    response = client.post("/students/", json={"name": "Test Student", "grade": "10", "school_id": test_school.id})
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Test Student"
    assert data["grade"] == "10"
    assert data["school_id"] == test_school.id
    assert "id" in data

def test_create_student_school_not_found(client: TestClient):
    """Test creating a student with a non-existent school."""
    response = client.post("/students/", json={"name": "Test Student", "grade": "10", "school_id": 999})
    assert response.status_code == 400
    assert response.json() == {"detail": "School not found"}

def test_list_students(client: TestClient, test_school):
    """Test listing all students."""
    client.post("/students/", json={"name": "Test Student 1", "grade": "10", "school_id": test_school.id})
    client.post("/students/", json={"name": "Test Student 2", "grade": "11", "school_id": test_school.id})
    
    response = client.get("/students/")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["name"] == "Test Student 1"
    assert data[1]["name"] == "Test Student 2"

def test_get_student(client: TestClient, test_school):
    """Test retrieving a single student by ID."""
    response = client.post("/students/", json={"name": "Test Student", "grade": "10", "school_id": test_school.id})
    student_id = response.json()["id"]
    
    response = client.get(f"/students/{student_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Test Student"
    assert data["grade"] == "10"

def test_get_student_not_found(client: TestClient):
    """Test retrieving a non-existent student."""
    response = client.get("/students/999")
    assert response.status_code == 404
    assert response.json() == {"detail": "Student not found"}

def test_update_student(client: TestClient, test_school):
    """Test updating a student's details."""
    response = client.post("/students/", json={"name": "Test Student", "grade": "10", "school_id": test_school.id})
    student_id = response.json()["id"]
    
    response = client.put(f"/students/{student_id}", json={"grade": "11"})
    assert response.status_code == 200
    data = response.json()
    assert data["grade"] == "11"

def test_update_student_not_found(client: TestClient):
    """Test updating a non-existent student."""
    response = client.put("/students/999", json={"grade": "11"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Student not found"}

def test_update_student_school_not_found(client: TestClient, test_school):
    """Test updating a student with a non-existent school."""
    response = client.post("/students/", json={"name": "Test Student", "grade": "10", "school_id": test_school.id})
    student_id = response.json()["id"]
    
    response = client.put(f"/students/{student_id}", json={"school_id": 999})
    assert response.status_code == 400
    assert response.json() == {"detail": "School not found"}

def test_delete_student(client: TestClient, test_school):
    """Test deleting a student."""
    response = client.post("/students/", json={"name": "Test Student", "grade": "10", "school_id": test_school.id})
    student_id = response.json()["id"]
    
    response = client.delete(f"/students/{student_id}")
    assert response.status_code == 204
    
    response = client.get(f"/students/{student_id}")
    assert response.status_code == 404

def test_delete_student_not_found(client: TestClient):
    """Test deleting a non-existent student."""
    response = client.delete("/students/999")
    assert response.status_code == 404
    assert response.json() == {"detail": "Student not found"}

def test_search_students_by_name(client: TestClient, test_school):
    """Test searching for students by name."""
    client.post("/students/", json={"name": "John Doe", "grade": "10", "school_id": test_school.id})
    client.post("/students/", json={"name": "Jane Smith", "grade": "11", "school_id": test_school.id})
    
    response = client.get("/students/search?name=John")
    assert response.status_code == 200
    data = response.json()
    assert data["total_items"] == 1
    assert data["data"][0]["name"] == "John Doe"

def test_search_students_by_grade(client: TestClient, test_school):
    """Test searching for students by grade."""
    client.post("/students/", json={"name": "John Doe", "grade": "10", "school_id": test_school.id})
    client.post("/students/", json={"name": "Jane Smith", "grade": "11", "school_id": test_school.id})
    
    response = client.get("/students/search?grade=11")
    assert response.status_code == 200
    data = response.json()
    assert data["total_items"] == 1
    assert data["data"][0]["name"] == "Jane Smith"

def test_search_students_by_school_id(client: TestClient, test_school, db_session):
    """Test searching for students by school ID."""
    school2 = School(name="Another School", location="Another Location")
    db_session.add(school2)
    db_session.commit()

    client.post("/students/", json={"name": "John Doe", "grade": "10", "school_id": test_school.id})
    client.post("/students/", json={"name": "Jane Smith", "grade": "11", "school_id": school2.id})
    
    response = client.get(f"/students/search?school_id={test_school.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["total_items"] == 1
    assert data["data"][0]["name"] == "John Doe"

def test_search_students_no_criteria(client: TestClient):
    """Test searching for students with no criteria."""
    response = client.get("/students/search")
    assert response.status_code == 400
    assert response.json() == {"detail": "Require at least one search parameter"}
