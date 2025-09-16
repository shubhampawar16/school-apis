
import os
import sys
import random
from faker import Faker
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text

# Add the project root to the Python path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, project_root)

from Student_api.database import Base, engine
from Student_api.models import School, Teacher, Student, student_teacher

# Create a new session
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
db = SessionLocal()

# --- Data for Pune Region ---
MALE_FIRST_NAMES = ["Aaditya", "Arnav", "Atharva", "Dev", "Ishaan", "Mihir", "Neel", "Om", "Parth", "Pranav", "Rohan", "Sahil", "Sameer", "Tanmay", "Yash"]
FEMALE_FIRST_NAMES = ["Aarya", "Aditi", "Ananya", "Gauri", "Isha", "Janhavi", "Kiara", "Myra", "Navya", "Pooja", "Riya", "Saanvi", "Shreya", "Tanvi", "Zara"]
LAST_NAMES = ["Deshpande", "Joshi", "Kulkarni", "Patil", "Pawar", "Shinde", "Chavan", "Jadhav", "More", "Gaikwad"]
SUBJECTS = ["English", "Marathi", "Hindi", "Mathematics", "Science", "Social Studies", "History", "Geography", "Art", "Craft", "Physical Education", "Music"]
PUNE_AREAS = ["Kothrud", "Deccan Gymkhana", "FC Road", "MG Road", "Koregaon Park", "Viman Nagar", "Aundh", "Baner", "Hinjewadi", "Wakad", "Pimpri", "Chinchwad", "Swargate", "Shivajinagar"]

def get_random_pune_name():
    """Generates a random Marathi name."""
    first_name = random.choice(MALE_FIRST_NAMES + FEMALE_FIRST_NAMES)
    last_name = random.choice(LAST_NAMES)
    return f"{first_name} {last_name}"

def clear_data():
    """Clears all data from the relevant tables."""
    print("Clearing existing data...")
    db.execute(student_teacher.delete())
    db.query(Student).delete()
    db.query(Teacher).delete()
    db.query(School).delete()
    db.commit()
    print("Data cleared.")

def populate_data():
    """Populates the database with Pune-specific data."""
    clear_data()

    # Create Schools in Pune
    num_schools = random.randint(10, 15)
    schools = []
    used_school_names = set()
    while len(schools) < num_schools:
        school_name = f"{random.choice(LAST_NAMES)} School, {random.choice(PUNE_AREAS)}"
        if school_name not in used_school_names:
            school = School(
                name=school_name,
                location="Pune"
            )
            schools.append(school)
            used_school_names.add(school_name)

    db.add_all(schools)
    db.commit()
    for school in schools:
        db.refresh(school)
    print(f"Created {len(schools)} schools in Pune.")

    # Create Teachers
    num_teachers = random.randint(30, 40)
    teachers = []
    for _ in range(num_teachers):
        teacher = Teacher(
            name=get_random_pune_name(),
            subject=random.choice(SUBJECTS),
            school_id=random.choice(schools).id,
            salary=random.randint(40000, 80000)
        )
        teachers.append(teacher)
    db.add_all(teachers)
    db.commit()
    for teacher in teachers:
        db.refresh(teacher)
    print(f"Created {len(teachers)} teachers.")

    # Create Students
    num_students = random.randint(400, 500)
    students = []
    for _ in range(num_students):
        student = Student(
            name=get_random_pune_name(),
            grade=str(random.randint(1, 10)), # Grades 1-10
            school_id=random.choice(schools).id
        )
        students.append(student)
    db.add_all(students)
    db.commit()
    for student in students:
        db.refresh(student)
    print(f"Created {len(students)} students.")

    # Associate students with teachers
    print("Associating students with teachers...")
    for student in students:
        school_teachers = [t for t in teachers if t.school_id == student.school_id]
        if school_teachers:
            num_assigned_teachers = random.randint(1, min(3, len(school_teachers)))
            assigned_teachers = random.sample(school_teachers, num_assigned_teachers)
            student.teachers.extend(assigned_teachers)
    db.commit()
    print("Associations complete.")

    print("\nDatabase has been populated with authentic Pune region data.")

if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    populate_data()
