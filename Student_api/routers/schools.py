"""FastAPI routes for managing `School` resources.

This module exposes CRUD endpoints for schools. All endpoints require an
authenticated user, enforced via dependency injection.
"""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_
from datetime import datetime, date

from ..database import get_db
from ..models import School
from ..schemas import (
    SchoolCreate, SchoolUpdate, SchoolOut, SchoolSearchParams, PaginatedSchoolResponse, SchoolSortBy
)
from ..auth import get_current_user


router = APIRouter(prefix="/schools", tags=["schools"])


@router.get("/search", response_model=PaginatedSchoolResponse)
def search_schools(
    name: str = Query(None, description="Filter by school name (starts with, case-insensitive)"),
    location: str = Query(None, description="Filter by location (contains, case-insensitive)"),
    created_from: date = Query(None, description="Filter schools created from this date (yyyy-mm-dd)"),
    created_to: date = Query(None, description="Filter schools created until this date (yyyy-mm-dd)"),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(20, ge=1, le=100, description="Number of items per page (max 100)"),
    sort_by: SchoolSortBy = Query(SchoolSortBy.id, description="Sort by field"),
    sort_order: str = Query("asc", description="Sort order (asc or desc)"),
    db: Session = Depends(get_db),
    _=Depends(get_current_user)
):
    """Search schools with flexible filtering and pagination.

    Requires at least one search parameter; otherwise returns 400.
    """
    params = SchoolSearchParams(
        name=name,
        location=location,
        created_from=created_from,
        created_to=created_to,
        page=page,
        page_size=page_size,
        sort_by=sort_by.value,
        sort_order=sort_order,
    )

    if not params.has_search_criteria():
        raise HTTPException(status_code=400, detail="Require at least one search parameter")

    query = db.query(School)
    filters = []

    if name is not None:
        filters.append(School.name.ilike(f"{name}%"))
    if location is not None:
        filters.append(School.location.ilike(f"%{location}%"))
    if created_from is not None:
        start_dt = datetime.combine(created_from, datetime.min.time())
        filters.append(School.created_at >= start_dt)
    if created_to is not None:
        end_dt = datetime.combine(created_to, datetime.max.time())
        filters.append(School.created_at <= end_dt)

    if filters:
        query = query.filter(and_(*filters))

    total_items = query.count()

    sort_column = getattr(School, sort_by.value)
    if sort_order == "desc":
        sort_column = sort_column.desc()
    query = query.order_by(sort_column)

    offset = (page - 1) * page_size
    schools = query.offset(offset).limit(page_size).all()

    total_pages = (total_items + page_size - 1) // page_size
    next_page = page + 1 if page < total_pages else None
    prev_page = page - 1 if page > 1 else None

    data = schools

    return PaginatedSchoolResponse(
        data=data,
        page=page,
        page_size=page_size,
        total_items=total_items,
        total_pages=total_pages,
        next_page=next_page,
        prev_page=prev_page,
    )

@router.post("/", response_model=SchoolOut, status_code=201)
def create_school(school: SchoolCreate, db: Session = Depends(get_db), _=Depends(get_current_user)):
    """Create a new school.

    Parameters:
        school: Request body validated by `SchoolCreate`.
        db: SQLAlchemy session provided by dependency.
        _: The authenticated user (unused value, required for auth).

    Returns:
        SchoolOut: The created school with empty `teacher_ids` and `student_ids`.

    Raises:
        HTTPException: 400 if a school with the same name already exists.
    """
    existing_school = db.query(School).filter(School.name == school.name).first()
    if existing_school:
        raise HTTPException(status_code=400, detail="School name already exists")
    db_school = School(**school.model_dump())
    db.add(db_school)
    db.commit()
    db.refresh(db_school)
    return db_school


@router.get("/", response_model=List[SchoolOut])
def list_schools(db: Session = Depends(get_db), _=Depends(get_current_user)):
    """List all schools for the authenticated user.

    Parameters:
        db: SQLAlchemy session provided by dependency.
        _: The authenticated user (unused value, required for auth).

    Returns:
        List[SchoolOut]: All schools with their associated teacher and student IDs.
        
    Raises:
        HTTPException: 500 if an error occurs while fetching the data.
    """
    try:
        schools = db.query(School).all()
        return schools
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"An error occurred while fetching schools: {e}")


@router.get("/{school_id}", response_model=SchoolOut)
def get_school(school_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    """Retrieve a single school by ID.

    Parameters:
        school_id: The ID of the school to retrieve.
        db: SQLAlchemy session provided by dependency.
        _: The authenticated user (unused value, required for auth).

    Returns:
        SchoolOut: The requested school.

    Raises:
        HTTPException: 404 if the school does not exist.
    """
    school = db.query(School).filter(School.id == school_id).first()
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    return school


@router.put("/{school_id}", response_model=SchoolOut)
def update_school(school_id: int, school_update: SchoolUpdate, db: Session = Depends(get_db), _=Depends(get_current_user)):
    """Update an existing school with partial fields.

    Parameters:
        school_id: The ID of the school to update.
        school_update: Request body validated by `SchoolUpdate`; supports partial updates.
        db: SQLAlchemy session provided by dependency.
        _: The authenticated user (unused value, required for auth).

    Returns:
        SchoolOut: The updated school.

    Raises:
        HTTPException: 404 if the school does not exist.
        HTTPException: 400 if a new `name` conflicts with an existing school's name.
    """
    db_school = db.query(School).filter(School.id == school_id).first()
    if not db_school:
        raise HTTPException(status_code=404, detail="School not found")
    update_data = school_update.model_dump(exclude_unset=True)
    if "name" in update_data:
        existing_school = db.query(School).filter(School.name == update_data["name"], School.id != school_id).first()
        if existing_school:
            raise HTTPException(status_code=400, detail="School name already exists")
    for key, value in update_data.items():
        setattr(db_school, key, value)
    db.commit()
    db.refresh(db_school)
    return db_school


@router.delete("/{school_id}", status_code=204)
def delete_school(school_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    """Delete a school by ID.

    Parameters:
        school_id: The ID of the school to delete.
        db: SQLAlchemy session provided by dependency.
        _: The authenticated user (unused value, required for auth).

    Returns:
        None: Responds with HTTP 204 No Content on success.

    Raises:
        HTTPException: 404 if the school does not exist.
    """
    db_school = db.query(School).filter(School.id == school_id).first()
    if not db_school:
        raise HTTPException(status_code=404, detail="School not found")
    db.delete(db_school)
    db.commit()
    return None