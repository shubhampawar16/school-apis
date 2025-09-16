"""Pydantic schemas (request/response models) for the Student API.

Defines input and output models for schools, teachers, students, relations, and
authentication workflows.
"""

from datetime import datetime, date
from enum import Enum
from typing import List, Optional, Any

from pydantic import BaseModel, field_validator, computed_field, Field, ConfigDict, ValidationInfo


class SchoolCreate(BaseModel):
    """Input model to create a `School`."""
    name: str
    location: Optional[str] = None


class SchoolUpdate(BaseModel):
    """Partial update model for `School`. All fields are optional."""
    name: Optional[str] = None
    location: Optional[str] = None


class SchoolOut(BaseModel):
    """Public representation of a `School` including related entity IDs."""
    id: int
    name: str
    location: Optional[str]
    created_at: datetime

    # These fields are populated from the ORM model but excluded from the final JSON output.
    teachers: List[Any] = Field(exclude=True, default=[])
    students: List[Any] = Field(exclude=True, default=[])

    @computed_field
    @property
    def teacher_ids(self) -> List[int]:
        """Dynamically gets teacher IDs from the 'teachers' relationship."""
        return [t.id for t in self.teachers]

    @computed_field
    @property
    def student_ids(self) -> List[int]:
        """Dynamically gets student IDs from the 'students' relationship."""
        return [s.id for s in self.students]

    model_config = ConfigDict(from_attributes=True)


class TeacherCreate(BaseModel):
    """Input model to create a `Teacher`."""
    name: str
    subject: Optional[str] = None
    school_id: int
    salary: Optional[int] = None


class TeacherUpdate(BaseModel):
    """Partial update model for `Teacher`. All fields are optional."""
    name: Optional[str] = None
    subject: Optional[str] = None
    school_id: Optional[int] = None
    salary: Optional[int] = None


class TeacherOut(BaseModel):
    """Public representation of a `Teacher` excluding sensitive fields (e.g., salary)."""
    id: int
    name: str
    subject: Optional[str]
    school_id: int
    created_at: datetime

    # This field is populated from the ORM model but excluded from the final JSON output.
    students: List[Any] = Field(exclude=True, default=[])

    @computed_field
    @property
    def student_ids(self) -> List[int]:
        return [s.id for s in self.students]

    model_config = ConfigDict(from_attributes=True)


class StudentCreate(BaseModel):
    """Input model to create a `Student`."""
    name: str
    grade: Optional[str] = None
    school_id: int


class StudentUpdate(BaseModel):
    """Partial update model for `Student`. All fields are optional."""
    name: Optional[str] = None
    grade: Optional[str] = None
    school_id: Optional[int] = None


class StudentOut(BaseModel):
    """Public representation of a `Student` including related teacher IDs."""
    id: int
    name: str
    grade: Optional[str]
    school_id: int
    created_at: datetime

    # This field is populated from the ORM model but excluded from the final JSON output.
    teachers: List[Any] = Field(exclude=True, default=[])

    @computed_field
    @property
    def teacher_ids(self) -> List[int]:
        return [t.id for t in self.teachers]

    model_config = ConfigDict(from_attributes=True)


class StudentFileOut(BaseModel):
    """Response model for a student's S3 file URL."""
    file_url: str
    file_name: str


class AssignTeachers(BaseModel):
    """Input model to assign multiple teachers to a student."""
    teacher_ids: List[int]


class TeacherSalaryUpdate(BaseModel):
    """Input model to update a teacher's salary."""
    salary: int


class TeacherSalaryOut(BaseModel):
    """Response model for a teacher's salary details."""
    teacher_id: int
    name: str
    salary: Optional[int]


class UserCreate(BaseModel):
    """Input model to register a new user account."""
    username: str
    password: str


class TokenResponse(BaseModel):
    """Response model containing an access and refresh token pair."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshTokenRequest(BaseModel):
    """Input model containing a refresh token used to issue new tokens."""
    refresh_token: str


class StudentSortBy(str, Enum):
    """Fields available for sorting students."""
    id = "id"
    name = "name"
    grade = "grade"
    school_id = "school_id"
    created_at = "created_at"


class StudentSearchParams(BaseModel):
    """Search parameters for filtering students."""
    name: Optional[str] = None
    grade: Optional[str] = None
    school_id: Optional[int] = None
    created_from: Optional[date] = None
    created_to: Optional[date] = None
    page: int = 1
    page_size: int = 20
    sort_by: str = "id"
    sort_order: str = "asc"

    @field_validator('page')
    def validate_page(cls, v):
        if v < 1:
            raise ValueError('page must be >= 1')
        return v

    @field_validator('page_size')
    def validate_page_size(cls, v):
        if v < 1 or v > 100:
            raise ValueError('page_size must be between 1 and 100')
        return v

    @field_validator('sort_order')
    def validate_sort_order(cls, v):
        if v not in ['asc', 'desc']:
            raise ValueError('sort_order must be "asc" or "desc"')
        return v

    @field_validator('created_to')
    def validate_date_range(cls, v, info: ValidationInfo):
        if v and 'created_from' in info.data and info.data['created_from'] and v < info.data['created_from']:
            raise ValueError('created_to must be after created_from')
        return v

    def has_search_criteria(self) -> bool:
        """Check if at least one search parameter is provided."""
        return any([
            self.name is not None,
            self.grade is not None,
            self.school_id is not None,
            self.created_from is not None,
            self.created_to is not None
        ])


class PaginatedStudentResponse(BaseModel):
    """Paginated response for student search results."""
    data: List[StudentOut]
    page: int
    page_size: int
    total_items: int
    total_pages: int
    next_page: Optional[int] = None
    prev_page: Optional[int] = None


class TeacherSortBy(str, Enum):
    """Fields available for sorting teachers."""
    id = "id"
    name = "name"
    subject = "subject"
    school_id = "school_id"
    created_at = "created_at"


class TeacherSearchParams(BaseModel):
    """Search parameters for filtering teachers."""
    name: Optional[str] = None
    subject: Optional[str] = None
    school_id: Optional[int] = None
    created_from: Optional[date] = None
    created_to: Optional[date] = None
    page: int = 1
    page_size: int = 20
    sort_by: str = "id"
    sort_order: str = "asc"

    @field_validator('page')
    def validate_page(cls, v):
        if v < 1:
            raise ValueError('page must be >= 1')
        return v

    @field_validator('page_size')
    def validate_page_size(cls, v):
        if v < 1 or v > 100:
            raise ValueError('page_size must be between 1 and 100')
        return v

    @field_validator('sort_order')
    def validate_sort_order(cls, v):
        if v not in ['asc', 'desc']:
            raise ValueError('sort_order must be "asc" or "desc"')
        return v

    @field_validator('created_to')
    def validate_date_range(cls, v, info: ValidationInfo):
        if v and 'created_from' in info.data and info.data['created_from'] and v < info.data['created_from']:
            raise ValueError('created_to must be after created_from')
        return v

    def has_search_criteria(self) -> bool:
        """Check if at least one search parameter is provided."""
        return any([
            self.name is not None,
            self.subject is not None,
            self.school_id is not None,
            self.created_from is not None,
            self.created_to is not None
        ])


class PaginatedTeacherResponse(BaseModel):
    """Paginated response for teacher search results."""
    data: List[TeacherOut]
    page: int
    page_size: int
    total_items: int
    total_pages: int
    next_page: Optional[int] = None
    prev_page: Optional[int] = None


class SchoolSortBy(str, Enum):
    """Fields available for sorting schools."""
    id = "id"
    name = "name"
    location = "location"
    created_at = "created_at"


class SchoolSearchParams(BaseModel):
    """Search parameters for filtering schools."""
    name: Optional[str] = None
    location: Optional[str] = None
    created_from: Optional[date] = None
    created_to: Optional[date] = None
    page: int = 1
    page_size: int = 20
    sort_by: str = "id"
    sort_order: str = "asc"

    @field_validator('page')
    def validate_page(cls, v):
        if v < 1:
            raise ValueError('page must be >= 1')
        return v

    @field_validator('page_size')
    def validate_page_size(cls, v):
        if v < 1 or v > 100:
            raise ValueError('page_size must be between 1 and 100')
        return v

    @field_validator('sort_order')
    def validate_sort_order(cls, v):
        if v not in ['asc', 'desc']:
            raise ValueError('sort_order must be "asc" or "desc"')
        return v

    @field_validator('created_to')
    def validate_date_range(cls, v, info: ValidationInfo):
        if v and 'created_from' in info.data and info.data['created_from'] and v < info.data['created_from']:
            raise ValueError('created_to must be after created_from')
        return v

    def has_search_criteria(self) -> bool:
        """Check if at least one search parameter is provided."""
        return any([
            self.name is not None,
            self.location is not None,
            self.created_from is not None,
            self.created_to is not None
        ])


class PaginatedSchoolResponse(BaseModel):
    """Paginated response for school search results."""
    data: List[SchoolOut]
    page: int
    page_size: int
    total_items: int
    total_pages: int
    next_page: Optional[int] = None
    prev_page: Optional[int] = None