import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, StaticPool
from sqlalchemy.orm import sessionmaker

from Student_api.main import app
from Student_api.database import Base, get_db
from Student_api.auth import get_current_user, require_admin
from Student_api.models import School, Teacher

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
        return {"username": "testuser", "is_admin": False}
    
    def override_require_admin():
        return {"username": "admin", "is_admin": True}

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    
    yield TestClient(app)
    
    del app.dependency_overrides[get_db]
    del app.dependency_overrides[get_current_user]

@pytest.fixture
def admin_client(db_session):
    """Fixture to provide a TestClient with admin privileges."""
    def override_get_db():
        yield db_session

    def override_get_current_user():
        return {"username": "admin_user", "is_admin": True}

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[require_admin] = override_get_current_user

    yield TestClient(app)

    del app.dependency_overrides[get_db]
    del app.dependency_overrides[get_current_user]
    del app.dependency_overrides[require_admin]


@pytest.fixture
def test_school(db_session):
    school = School(name="Test School", location="Test Location")
    db_session.add(school)
    db_session.commit()
    db_session.refresh(school)
    return school


def test_create_teacher(client: TestClient, test_school):
    """Test creating a new teacher."""
    response = client.post("/teachers/", json={"name": "Test Teacher", "subject": "Math", "school_id": test_school.id})
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Test Teacher"
    assert data["subject"] == "Math"
    assert data["school_id"] == test_school.id
    assert "id" in data

def test_create_teacher_school_not_found(client: TestClient):
    """Test creating a teacher with a non-existent school."""
    response = client.post("/teachers/", json={"name": "Test Teacher", "subject": "Math", "school_id": 999})
    assert response.status_code == 400
    assert response.json() == {"detail": "School not found"}

def test_list_teachers(client: TestClient, test_school):
    """Test listing all teachers."""
    client.post("/teachers/", json={"name": "Test Teacher 1", "subject": "Math", "school_id": test_school.id})
    client.post("/teachers/", json={"name": "Test Teacher 2", "subject": "Science", "school_id": test_school.id})
    
    response = client.get("/teachers/")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["name"] == "Test Teacher 1"
    assert data[1]["name"] == "Test Teacher 2"

def test_get_teacher(client: TestClient, test_school):
    """Test retrieving a single teacher by ID."""
    response = client.post("/teachers/", json={"name": "Test Teacher", "subject": "Math", "school_id": test_school.id})
    teacher_id = response.json()["id"]
    
    response = client.get(f"/teachers/{teacher_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Test Teacher"
    assert data["subject"] == "Math"

def test_get_teacher_not_found(client: TestClient):
    """Test retrieving a non-existent teacher."""
    response = client.get("/teachers/999")
    assert response.status_code == 404
    assert response.json() == {"detail": "Teacher not found"}

def test_update_teacher(client: TestClient, test_school):
    """Test updating a teacher's details."""
    response = client.post("/teachers/", json={"name": "Test Teacher", "subject": "Math", "school_id": test_school.id})
    teacher_id = response.json()["id"]
    
    response = client.put(f"/teachers/{teacher_id}", json={"subject": "Science"})
    assert response.status_code == 200
    data = response.json()
    assert data["subject"] == "Science"

def test_update_teacher_not_found(client: TestClient):
    """Test updating a non-existent teacher."""
    response = client.put("/teachers/999", json={"subject": "Science"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Teacher not found"}

def test_update_teacher_school_not_found(client: TestClient, test_school):
    """Test updating a teacher with a non-existent school."""
    response = client.post("/teachers/", json={"name": "Test Teacher", "subject": "Math", "school_id": test_school.id})
    teacher_id = response.json()["id"]
    
    response = client.put(f"/teachers/{teacher_id}", json={"school_id": 999})
    assert response.status_code == 400
    assert response.json() == {"detail": "School not found"}

def test_delete_teacher(client: TestClient, test_school):
    """Test deleting a teacher."""
    response = client.post("/teachers/", json={"name": "Test Teacher", "subject": "Math", "school_id": test_school.id})
    teacher_id = response.json()["id"]
    
    response = client.delete(f"/teachers/{teacher_id}")
    assert response.status_code == 204
    
    response = client.get(f"/teachers/{teacher_id}")
    assert response.status_code == 404

def test_delete_teacher_not_found(client: TestClient):
    """Test deleting a non-existent teacher."""
    response = client.delete("/teachers/999")
    assert response.status_code == 404
    assert response.json() == {"detail": "Teacher not found"}

def test_search_teachers_by_name(client: TestClient, test_school):
    """Test searching for teachers by name."""
    client.post("/teachers/", json={"name": "John Doe", "subject": "Math", "school_id": test_school.id})
    client.post("/teachers/", json={"name": "Jane Smith", "subject": "Science", "school_id": test_school.id})
    
    response = client.get("/teachers/search?name=John")
    assert response.status_code == 200
    data = response.json()
    assert data["total_items"] == 1
    assert data["data"][0]["name"] == "John Doe"

def test_search_teachers_by_subject(client: TestClient, test_school):
    """Test searching for teachers by subject."""
    client.post("/teachers/", json={"name": "John Doe", "subject": "Math", "school_id": test_school.id})
    client.post("/teachers/", json={"name": "Jane Smith", "subject": "Science", "school_id": test_school.id})
    
    response = client.get("/teachers/search?subject=Science")
    assert response.status_code == 200
    data = response.json()
    assert data["total_items"] == 1
    assert data["data"][0]["name"] == "Jane Smith"

def test_search_teachers_by_school_id(client: TestClient, test_school, db_session):
    """Test searching for teachers by school ID."""
    school2 = School(name="Another School", location="Another Location")
    db_session.add(school2)
    db_session.commit()

    client.post("/teachers/", json={"name": "John Doe", "subject": "Math", "school_id": test_school.id})
    client.post("/teachers/", json={"name": "Jane Smith", "subject": "Science", "school_id": school2.id})
    
    response = client.get(f"/teachers/search?school_id={test_school.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["total_items"] == 1
    assert data["data"][0]["name"] == "John Doe"

def test_search_teachers_no_criteria(client: TestClient):
    """Test searching for teachers with no criteria."""
    response = client.get("/teachers/search")
    assert response.status_code == 400
    assert response.json() == {"detail": "Require at least one search parameter"}

def test_get_teacher_salary_admin(admin_client: TestClient, test_school):
    """Test getting a teacher's salary as an admin."""
    response = admin_client.post("/teachers/", json={"name": "Test Teacher", "subject": "Math", "school_id": test_school.id, "salary": 50000})
    teacher_id = response.json()["id"]
    
    response = admin_client.get(f"/teachers/{teacher_id}/salary")
    assert response.status_code == 200
    data = response.json()
    assert data["salary"] == 50000

def test_get_teacher_salary_non_admin(client: TestClient, test_school):
    """Test getting a teacher's salary as a non-admin (should fail)."""
    response = client.post("/teachers/", json={"name": "Test Teacher", "subject": "Math", "school_id": test_school.id, "salary": 50000})
    teacher_id = response.json()["id"]
    
    response = client.get(f"/teachers/{teacher_id}/salary")
    assert response.status_code == 403

def test_update_teacher_salary_admin(admin_client: TestClient, test_school):
    """Test updating a teacher's salary as an admin."""
    response = admin_client.post("/teachers/", json={"name": "Test Teacher", "subject": "Math", "school_id": test_school.id, "salary": 50000})
    teacher_id = response.json()["id"]
    
    response = admin_client.put(f"/teachers/{teacher_id}/salary", json={"salary": 60000})
    assert response.status_code == 200
    data = response.json()
    assert data["salary"] == 60000

def test_update_teacher_salary_non_admin(client: TestClient, test_school):
    """Test updating a teacher's salary as a non-admin (should fail)."""
    response = client.post("/teachers/", json={"name": "Test Teacher", "subject": "Math", "school_id": test_school.id, "salary": 50000})
    teacher_id = response.json()["id"]
    
    response = client.put(f"/teachers/{teacher_id}/salary", json={"salary": 60000})
    assert response.status_code == 403
