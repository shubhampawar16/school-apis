"""SQLAlchemy ORM models for the Student API domain.

Defines models for `School`, `Teacher`, `Student`, and `User`, as well as the
association table that links students and teachers.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Table, Boolean
from sqlalchemy.orm import relationship

from .database import Base


student_teacher = Table(
    'student_teacher',
    Base.metadata,
    Column('student_id', Integer, ForeignKey('students.id'), primary_key=True),
    Column('teacher_id', Integer, ForeignKey('teachers.id'), primary_key=True),
    Column('assigned_at', DateTime, default=datetime.utcnow) # This is correct for the table construct
)


class School(Base):
    """Represents a school that contains teachers and students."""
    __tablename__ = "schools"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True, nullable=False)
    location = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    teachers = relationship("Teacher", back_populates="school", cascade="all, delete-orphan")
    students = relationship("Student", back_populates="school", cascade="all, delete-orphan")


class Teacher(Base):
    """Represents a teacher employed by a `School` and teaching `Student`s.

    Many-to-many relation with `Student` through `student_teacher`.
    """
    __tablename__ = "teachers"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    subject = Column(String, nullable=True)
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=False)
    salary = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    school = relationship("School", back_populates="teachers")
    students = relationship("Student", secondary=student_teacher, back_populates="teachers")


class Student(Base):
    """Represents a student enrolled in a `School` and taught by teachers.

    Many-to-many relation with `Teacher` through `student_teacher`.
    """
    __tablename__ = "students"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    grade = Column(String, nullable=True)
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    school = relationship("School", back_populates="students")
    teachers = relationship("Teacher", secondary=student_teacher, back_populates="students")
    files = relationship("S3File", back_populates="student", cascade="all, delete-orphan")


class User(Base):
    """Represents an application user for authentication and authorization."""
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class S3File(Base):
    """Represents a file stored in S3."""
    __tablename__ = "s3_files"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    file_path = Column(String, nullable=False)
    document_type = Column(String, nullable=True)
    upload_time = Column(DateTime, default=datetime.utcnow)
    s3_bucket = Column(String, nullable=False)

    student = relationship("Student", back_populates="files")
