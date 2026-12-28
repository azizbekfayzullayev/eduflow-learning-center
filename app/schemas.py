from pydantic import BaseModel, Field


class TestCreate(BaseModel):
    student_id: int
    subject_id: int
    percentage: int = Field(ge=0, le=100)
    comment: str | None = None


class AttendanceCreate(BaseModel):
    student_id: int
    status: str
    comment: str | None = None


class HomeworkCreate(BaseModel):
    student_id: int
    subject_id: int
    status: str
    comment: str | None = None


class DebtCreate(BaseModel):
    student_id: int
    amount: float = Field(gt=0)
    due_date: str
    comment: str | None = None


class RatingOut(BaseModel):
    student_id: int
    attendance_score: int
    test_score: int
    activity_score: int
    discipline_score: int
    homework_score: int
    development_score: int
    total_score: int
    status_label: str
    rank: int | None
