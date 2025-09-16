"""FastAPI routes for managing `Student` resources.

This module exposes CRUD endpoints for students. All endpoints require an
authenticated user, enforced via dependency injection.
"""

from typing import List
import io
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, func
from datetime import datetime, date, timedelta
from botocore.exceptions import NoCredentialsError, ClientError

from ..database import get_db
from ..models import Student, School, S3File
from ..schemas import (
    StudentCreate, StudentUpdate, StudentOut, StudentSearchParams, PaginatedStudentResponse, StudentSortBy, StudentFileOut
)
from ..auth import get_current_user
from ..s3_utils import upload_file_to_s3, get_s3_file_url, s3_client
import os

router = APIRouter(prefix="/students", tags=["students"])


@router.post("/", response_model=StudentOut, status_code=201)
def create_student(student: StudentCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Create a new student.

    Parameters:
        student: Request body validated by `StudentCreate`.
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user (unused value, required for auth).

    Returns:
        StudentOut: The created student with empty `teacher_ids` by default.

    Raises:
        HTTPException: 400 if the referenced school does not exist.
    """
    school = db.query(School).filter(School.id == student.school_id).first()
    if not school:
        raise HTTPException(status_code=400, detail="School not found")
    db_student = Student(**student.model_dump())
    db.add(db_student)
    db.commit()
    db.refresh(db_student)
    return db_student


@router.post("/{student_id}/upload", response_model=StudentOut)
def upload_student_file(
    student_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Upload a file for a specific student and store it in S3.

    Parameters:
        student_id: The ID of the student to upload the file for.
        file: The file to upload.
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user.

    Returns:
        StudentOut: The updated student with the S3 file key.

    Raises:
        HTTPException: 404 if the student does not exist.
        HTTPException: 500 if the file could not be uploaded to S3.
        HTTPException: 400 if the file type is not supported.
        HTTPException: 413 if the file size is too large.
    """
    db_student = db.query(Student).filter(Student.id == student_id).first()
    if not db_student:
        raise HTTPException(status_code=404, detail="Student not found")

    # Validate file type
    allowed_content_types = ["image/jpeg", "image/png", "image/gif", "text/plain", "application/pdf"]
    if file.content_type not in allowed_content_types:
        raise HTTPException(status_code=400, detail=f"File type not supported. Supported types are: {', '.join(allowed_content_types)}")

    # Validate file size (10MB limit)
    if file.size > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File size exceeds the 10MB limit")

    object_name = upload_file_to_s3(file.file, file.filename)
    if not object_name:
        raise HTTPException(status_code=500, detail="Could not upload file to S3")

    s3_file = S3File(
        student_id=student_id,
        file_path=object_name,
        s3_bucket=os.getenv("S3_BUCKET_NAME"),
        document_type=file.filename
    )
    db.add(s3_file)
    
    db.commit()
    db.refresh(db_student)
    return db_student


@router.get("/{student_id}/download-document")
def download_student_document(student_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """
    Download a student's document from S3.

    Parameters:
        student_id: The ID of the student to get the file for.
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user.

    Returns:
        StreamingResponse: The student's document.

    Raises:
        HTTPException: 404 if the student does not exist or has no file.
    """
    s3_file = db.query(S3File).filter(S3File.student_id == student_id).order_by(S3File.upload_time.desc()).first()
    if not s3_file:
        raise HTTPException(status_code=404, detail="File not found for this student")

    try:
        file_obj = s3_client.get_object(Bucket=os.getenv("S3_BUCKET_NAME"), Key=s3_file.file_path)
        file_content = file_obj['Body'].read()
        return StreamingResponse(io.BytesIO(file_content), media_type="application/octet-stream", headers={"Content-Disposition": f"attachment; filename={s3_file.document_type}"})
    except NoCredentialsError:
        raise HTTPException(status_code=401, detail="AWS credentials not found")
    except ClientError as e:
        if e.response['Error']['Code'] == 'NoSuchKey':
            raise HTTPException(status_code=404, detail="File not found")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/", response_model=List[StudentOut])
def list_students(page: int = 1, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """List students with pagination (10 per page) for the authenticated user.

    Parameters:
        page: 1-based page number (default 1).
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user (unused value, required for auth).

    Returns:
        List[StudentOut]: Up to 10 students for the requested page with their associated teacher IDs.

    Raises:
        HTTPException: 400 if `page` is less than 1.
    """
    if page < 1:
        raise HTTPException(status_code=400, detail="page must be >= 1")
    limit = 10
    offset = (page - 1) * limit
    students = db.query(Student).offset(offset).limit(limit).all()
    return students


@router.get("/search", response_model=PaginatedStudentResponse)
def search_students(
    name: str = Query(None, description="Filter by student name (starts with, case-insensitive)"),
    grade: str = Query(None, description="Filter by exact grade match"),
    school_id: int = Query(None, description="Filter by school ID"),
    created_from: date = Query(None, description="Filter students created from this date (yyyy-mm-dd)"),
    created_to: date = Query(None, description="Filter students created until this date (yyyy-mm-dd)"),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(20, ge=1, le=100, description="Number of items per page (max 100)"),
    sort_by: StudentSortBy = Query(StudentSortBy.id, description="Sort by field"),
    sort_order: str = Query("asc", description="Sort order (asc or desc)"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Search students with flexible filtering and pagination.

    Parameters:
        name: Filter by student name using 'starts with' condition (case-insensitive).
        grade: Filter by exact grade match.
        school_id: Filter by school ID.
        created_from: Filter students created from this date.
        created_to: Filter students created until this date.
        page: Page number (1-based, default 1).
        page_size: Number of items per page (default 20, max 100).
        sort_by: Field to sort by (default 'id').
        sort_order: Sort order - 'asc' or 'desc' (default 'asc').
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user (unused value, required for auth).

    Returns:
        PaginatedStudentResponse: Paginated list of students matching the search criteria.

    Raises:
        HTTPException: 400 if no search parameters are provided or validation fails.
    """
    # Create search params object for validation
    search_params = StudentSearchParams(
        name=name,
        grade=grade,
        school_id=school_id,
        created_from=created_from,
        created_to=created_to,
        page=page,
        page_size=page_size,
        sort_by=sort_by.value,
        sort_order=sort_order
    )
    
    # Check if at least one search parameter is provided
    if not search_params.has_search_criteria():
        raise HTTPException(
            status_code=400, 
            detail="Require at least one search parameter"
        )
    
    # Build query with filters
    query = db.query(Student)
    
    # Apply filters
    filters = []
    
    if name is not None:
        filters.append(Student.name.ilike(f"{name}%"))
    
    if grade is not None:
        filters.append(Student.grade == grade)
    
    if school_id is not None:
        filters.append(Student.school_id == school_id)
    
    if created_from is not None:
        start_dt = datetime.combine(created_from, datetime.min.time())
        filters.append(Student.created_at >= start_dt)
    
    if created_to is not None:
        end_dt = datetime.combine(created_to, datetime.max.time())
        filters.append(Student.created_at <= end_dt)
    
    if filters:
        query = query.filter(and_(*filters))
    
    # Get total count for pagination
    total_items = query.count()
    
    # Apply sorting
    sort_column = getattr(Student, sort_by.value)
    if sort_order == "desc":
        sort_column = sort_column.desc()
    query = query.order_by(sort_column)
    
    # Apply pagination
    offset = (page - 1) * page_size
    students = query.offset(offset).limit(page_size).all()
    
    # Calculate pagination info
    total_pages = (total_items + page_size - 1) // page_size
    next_page = page + 1 if page < total_pages else None
    prev_page = page - 1 if page > 1 else None
    
    return PaginatedStudentResponse(
        data=students,
        page=page,
        page_size=page_size,
        total_items=total_items,
        total_pages=total_pages,
        next_page=next_page,
        prev_page=prev_page
    )


@router.get("/{student_id}", response_model=StudentOut)
def get_student(student_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Retrieve a single student by ID.

    Parameters:
        student_id: The ID of the student to retrieve.
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user (unused value, required for auth).

    Returns:
        StudentOut: The requested student.

    Raises:
        HTTPException: 404 if the student does not exist.
    """
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return student


@router.put("/{student_id}", response_model=StudentOut)
def update_student(student_id: int, student_update: StudentUpdate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Update an existing student with partial fields.

    Parameters:
        student_id: The ID of the student to update.
        student_update: Request body validated by `StudentUpdate`; supports partial updates.
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user (unused value, required for auth).

    Returns:
        StudentOut: The updated student.

    Raises:
        HTTPException: 404 if the student does not exist.
        HTTPException: 400 if a provided `school_id` does not correspond to an existing school.
    """
    db_student = db.query(Student).filter(Student.id == student_id).first()
    if not db_student:
        raise HTTPException(status_code=404, detail="Student not found")
    update_data = student_update.model_dump(exclude_unset=True)
    if "school_id" in update_data:
        school = db.query(School).filter(School.id == update_data["school_id"]).first()
        if not school:
            raise HTTPException(status_code=400, detail="School not found")
    for key, value in update_data.items():
        setattr(db_student, key, value)
    db.commit()
    db.refresh(db_student)
    return db_student


@router.delete("/{student_id}", status_code=204)
def delete_student(student_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Delete a student by ID.

    Parameters:
        student_id: The ID of the student to delete.
        db: SQLAlchemy session provided by dependency.
        current_user: The authenticated user (unused value, required for auth).

    Returns:
        None: Responds with HTTP 204 No Content on success.

    Raises:
        HTTPException: 404 if the student does not exist.
    """
    db_student = db.query(Student).filter(Student.id == student_id).first()
    if not db_student:
        raise HTTPException(status_code=404, detail="Student not found")
    db.delete(db_student)
    db.commit()
    return None
