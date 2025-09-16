"""FastAPI routes for managing `Teacher` resources.

This module defines CRUD endpoints for teachers as well as admin-only salary
operations. All non-admin endpoints require an authenticated user. Admin-only
endpoints require elevated privileges enforced via dependency injection.
"""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_
from datetime import datetime, date

from ..database import get_db
from ..models import Teacher, School
from ..schemas import (
    TeacherCreate, TeacherUpdate, TeacherOut, TeacherSearchParams, PaginatedTeacherResponse, TeacherSortBy,
    TeacherSalaryUpdate, TeacherSalaryOut
)
from ..auth import get_current_user, require_admin


router = APIRouter(prefix="/teachers", tags=["teachers"])


@router.get("/search", response_model=PaginatedTeacherResponse)
def search_teachers(
    name: str = Query(None, description="Filter by teacher name (starts with, case-insensitive)"),
    subject: str = Query(None, description="Filter by exact subject match"),
    school_id: int = Query(None, description="Filter by school ID"),
    created_from: date = Query(None, description="Filter teachers created from this date (yyyy-mm-dd)"),
    created_to: date = Query(None, description="Filter teachers created until this date (yyyy-mm-dd)"),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(20, ge=1, le=100, description="Number of items per page (max 100)"),
    sort_by: TeacherSortBy = Query(TeacherSortBy.id, description="Sort by field"),
    sort_order: str = Query("asc", description="Sort order (asc or desc)"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Search teachers with flexible filtering and pagination.

    Requires at least one search parameter; otherwise returns 400.
    """
    params = TeacherSearchParams(
        name=name,
        subject=subject,
        school_id=school_id,
        created_from=created_from,
        created_to=created_to,
        page=page,
        page_size=page_size,
        sort_by=sort_by.value,
        sort_order=sort_order,
    )

    if not params.has_search_criteria():
        raise HTTPException(status_code=400, detail="Require at least one search parameter")

    query = db.query(Teacher)
    filters = []

    if name is not None:
        filters.append(Teacher.name.ilike(f"{name}%"))
    if subject is not None:
        filters.append(Teacher.subject == subject)
    if school_id is not None:
        filters.append(Teacher.school_id == school_id)
    if created_from is not None:
        start_dt = datetime.combine(created_from, datetime.min.time())
        filters.append(Teacher.created_at >= start_dt)
    if created_to is not None:
        end_dt = datetime.combine(created_to, datetime.max.time())
        filters.append(Teacher.created_at <= end_dt)

    if filters:
        query = query.filter(and_(*filters))

    total_items = query.count()

    sort_column = getattr(Teacher, sort_by.value)
    if sort_order == "desc":
        sort_column = sort_column.desc()
    query = query.order_by(sort_column)

    offset = (page - 1) * page_size
    rows = query.offset(offset).limit(page_size).all()

    total_pages = (total_items + page_size - 1) // page_size
    next_page = page + 1 if page < total_pages else None
    prev_page = page - 1 if page > 1 else None

    return PaginatedTeacherResponse(
        data=rows,
        page=page,
        page_size=page_size,
        total_items=total_items,
        total_pages=total_pages,
        next_page=next_page,
        prev_page=prev_page,
    )


@router.post("/", response_model=TeacherOut, status_code=201)
def create_teacher(teacher: TeacherCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Create a new teacher.

    Parameters:
        teacher: Request body validated by `TeacherCreate`.
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user (unused value, required for auth).

    Returns:
        TeacherOut: The created teacher with empty `student_ids` by default.

    Raises:
        HTTPException: 400 if the referenced school does not exist.
    """
    school = db.query(School).filter(School.id == teacher.school_id).first()
    if not school:
        raise HTTPException(status_code=400, detail="School not found")
    db_teacher = Teacher(**teacher.model_dump())
    db.add(db_teacher)
    db.commit()
    db.refresh(db_teacher)
    return db_teacher


@router.get("/", response_model=List[TeacherOut])
def list_teachers(page: int = 1, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """List teachers with pagination (10 per page) for the authenticated user.

    Parameters:
        page: 1-based page number (default 1).
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user (unused value, required for auth).

    Returns:
        List[TeacherOut]: Up to 10 teachers for the requested page with their associated student IDs.

    Raises:
        HTTPException: 400 if `page` is less than 1.
    """
    if page < 1:
        raise HTTPException(status_code=400, detail="page must be >= 1")
    limit = 10
    offset = (page - 1) * limit
    teachers = db.query(Teacher).offset(offset).limit(limit).all()
    return teachers


@router.get("/{teacher_id}", response_model=TeacherOut)
def get_teacher(teacher_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Retrieve a single teacher by ID.

    Parameters:
        teacher_id: The ID of the teacher to retrieve.
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user (unused value, required for auth).

    Returns:
        TeacherOut: The requested teacher.

    Raises:
        HTTPException: 404 if the teacher does not exist.
    """
    teacher = db.query(Teacher).filter(Teacher.id == teacher_id).first()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found")
    return teacher


@router.put("/{teacher_id}", response_model=TeacherOut)
def update_teacher(teacher_id: int, teacher_update: TeacherUpdate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Update an existing teacher with partial fields.

    Parameters:
        teacher_id: The ID of the teacher to update.
        teacher_update: Request body validated by `TeacherUpdate`; supports partial updates.
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user (unused value, required for auth).

    Returns:
        TeacherOut: The updated teacher.

    Raises:
        HTTPException: 404 if the teacher does not exist.
        HTTPException: 400 if a provided `school_id` does not correspond to an existing school.
    """
    db_teacher = db.query(Teacher).filter(Teacher.id == teacher_id).first()
    if not db_teacher:
        raise HTTPException(status_code=404, detail="Teacher not found")
    update_data = teacher_update.model_dump(exclude_unset=True)
    if "school_id" in update_data:
        school = db.query(School).filter(School.id == update_data["school_id"]).first()
        if not school:
            raise HTTPException(status_code=400, detail="School not found")
    for key, value in update_data.items():
        setattr(db_teacher, key, value)
    db.commit()
    db.refresh(db_teacher)
    return db_teacher


@router.delete("/{teacher_id}", status_code=204)
def delete_teacher(teacher_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Delete a teacher by ID.

    Parameters:
        teacher_id: The ID of the teacher to delete.
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user (unused value, required for auth).

    Returns:
        None: Responds with HTTP 204 No Content on success.

    Raises:
        HTTPException: 404 if the teacher does not exist.
    """
    db_teacher = db.query(Teacher).filter(Teacher.id == teacher_id).first()
    if not db_teacher:
        raise HTTPException(status_code=404, detail="Teacher not found")
    db.delete(db_teacher)
    db.commit()
    return None


@router.get("/{teacher_id}/salary", response_model=TeacherSalaryOut)
def get_teacher_salary(teacher_id: int, db: Session = Depends(get_db), _: str = Depends(require_admin)):
    """Get a teacher's salary (admin only).

    Parameters:
        teacher_id: The ID of the teacher whose salary is requested.
        db: SQLAlchemy session provided by dependency.
        _: Placeholder for the admin requirement dependency (value unused).

    Returns:
        TeacherSalaryOut: The teacher's ID, name, and salary.

    Raises:
        HTTPException: 404 if the teacher does not exist.
    """
    teacher = db.query(Teacher).filter(Teacher.id == teacher_id).first()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found")
    return {"teacher_id": teacher.id, "name": teacher.name, "salary": teacher.salary}


@router.put("/{teacher_id}/salary", response_model=TeacherSalaryOut)
def update_teacher_salary(teacher_id: int, payload: TeacherSalaryUpdate, db: Session = Depends(get_db), _: str = Depends(require_admin)):
    """Update a teacher's salary (admin only).

    Parameters:
        teacher_id: The ID of the teacher whose salary is to be updated.
        payload: Request body validated by `TeacherSalaryUpdate`.
        db: SQLAlchemy session provided by dependency.
        _: Placeholder for the admin requirement dependency (value unused).

    Returns:
        TeacherSalaryOut: The teacher's ID, name, and updated salary.

    Raises:
        HTTPException: 404 if the teacher does not exist.
        HTTPException: 422 if the payload is invalid.
    """
    teacher = db.query(Teacher).filter(Teacher.id == teacher_id).first()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found")

    teacher.salary = payload.salary
    db.commit()
    db.refresh(teacher)
    return {"teacher_id": teacher.id, "name": teacher.name, "salary": teacher.salary}