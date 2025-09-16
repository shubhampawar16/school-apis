"""FastAPI routes for managing relations between students and teachers.

This module provides endpoints to assign one or more teachers to a student
and to remove a teacher assignment from a student. All endpoints require an
authenticated user, enforced via dependency injection.
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Student, Teacher
from ..schemas import AssignTeachers
from ..auth import get_current_user


router = APIRouter(prefix="/students", tags=["relations"])


@router.post("/{student_id}/teachers/", status_code=201)
def assign_teachers(student_id: int, assign: AssignTeachers, db: Session = Depends(get_db), _=Depends(get_current_user)):
    """Assign multiple teachers to a student.

    Parameters:
        student_id: The ID of the student receiving assignments.
        assign: Request body with a list of teacher IDs (`teacher_ids`).
        db: SQLAlchemy session provided by dependency.
        _: The authenticated user (unused value, required for auth).

    Returns:
        dict: A dictionary with key `assigned` containing the list of teacher IDs
        that were successfully assigned.

    Raises:
        HTTPException: 404 if the student does not exist.
        HTTPException: 400 if any specified teacher does not exist.
        HTTPException: 409 if a teacher is already assigned to the student.
    """
    db_student = db.query(Student).filter(Student.id == student_id).first()
    if not db_student:
        raise HTTPException(status_code=404, detail="Student not found")

    if not assign.teacher_ids:
        return {"assigned": []}

    # Fetch all teachers in one query
    teachers: List[Teacher] = db.query(Teacher).filter(Teacher.id.in_(assign.teacher_ids)).all()
    found_teacher_ids = {t.id for t in teachers}

    # Check for non-existent teachers
    for teacher_id in assign.teacher_ids:
        if teacher_id not in found_teacher_ids:
            raise HTTPException(status_code=400, detail=f"Teacher with id {teacher_id} not found")

    # Assign teachers
    for db_teacher in teachers:
        if db_teacher in db_student.teachers:
            # Or you could just ignore it and continue
            raise HTTPException(status_code=409, detail=f"Teacher {db_teacher.id} already assigned to student")
        db_student.teachers.append(db_teacher)

    db.commit()
    return {"assigned": sorted(list(found_teacher_ids))}


@router.delete("/{student_id}/teachers/{teacher_id}", status_code=204)
def remove_teacher(student_id: int, teacher_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    """Remove a teacher assignment from a student.

    Parameters:
        student_id: The ID of the student.
        teacher_id: The ID of the teacher to remove from the student.
        db: SQLAlchemy session provided by dependency.
        _: The authenticated user (unused value, required for auth).

    Returns:
        None: Responds with HTTP 204 No Content on success.

    Raises:
        HTTPException: 404 if the student does not exist.
        HTTPException: 404 if the teacher does not exist.
        HTTPException: 404 if the teacher is not assigned to the student.
    """
    db_student = db.query(Student).filter(Student.id == student_id).first()
    if not db_student:
        raise HTTPException(status_code=404, detail="Student not found")
    db_teacher = db.query(Teacher).filter(Teacher.id == teacher_id).first()
    if not db_teacher:
        raise HTTPException(status_code=404, detail="Teacher not found")
    if db_teacher not in db_student.teachers:
        raise HTTPException(status_code=404, detail="Assignment not found")
    db_student.teachers.remove(db_teacher)
    db.commit()
    return None
