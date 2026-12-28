from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    ActivityRecord,
    Attendance,
    Debt,
    DisciplineRecord,
    Group,
    HomeworkRecord,
    RatingResult,
    Student,
    Subject,
    TestResult,
)

logger = logging.getLogger(__name__)

PERIOD_NAME = "Current term"
VALID_ATTENDANCE = {"present", "absent", "late", "excused"}
VALID_HOMEWORK = {"done", "partial", "not_done"}


def clamp(value: int | float, min_value: int = 0, max_value: int = 100) -> int:
    return max(min_value, min(max_value, round(value)))


def calculate_test_score_from_percentage(percentage: int) -> int:
    if percentage >= 90:
        return 25
    if percentage >= 80:
        return 20
    if percentage >= 70:
        return 15
    if percentage >= 60:
        return 10
    return 5


def get_status_label(total_score: int) -> str:
    if total_score >= 90:
        return "Excellent"
    if total_score >= 75:
        return "Good"
    if total_score >= 60:
        return "Satisfactory"
    return "Needs attention"


def calculate_attendance_score(db: Session, student_id: int) -> int:
    rows = db.scalars(select(Attendance).where(Attendance.student_id == student_id)).all()
    if not rows:
        return 0

    weights = {
        "present": 1.0,
        "late": 0.7,
        "excused": 0.8,
        "absent": 0.0,
    }
    earned = sum(weights.get(row.status, 0.0) for row in rows)
    return clamp((earned / len(rows)) * 30, 0, 30)


def calculate_test_score(db: Session, student_id: int) -> int:
    avg_percentage = db.scalar(
        select(func.avg(TestResult.percentage)).where(TestResult.student_id == student_id)
    )
    if avg_percentage is None:
        return 0
    return calculate_test_score_from_percentage(int(avg_percentage))


def calculate_activity_score(db: Session, student_id: int) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(ActivityRecord.points), 0)).where(
            ActivityRecord.student_id == student_id
        )
    )
    return clamp(int(total or 0), 0, 15)


def calculate_discipline_score(db: Session, student_id: int) -> int:
    delta = db.scalar(
        select(func.coalesce(func.sum(DisciplineRecord.points), 0)).where(
            DisciplineRecord.student_id == student_id
        )
    )
    return clamp(10 + int(delta or 0), 0, 10)


def calculate_homework_score(db: Session, student_id: int) -> int:
    avg_score = db.scalar(
        select(func.avg(HomeworkRecord.score)).where(HomeworkRecord.student_id == student_id)
    )
    if avg_score is None:
        return 0
    return clamp(float(avg_score), 0, 10)


def calculate_development_score(db: Session, student_id: int) -> int:
    tests = db.scalars(
        select(TestResult)
        .where(TestResult.student_id == student_id)
        .order_by(TestResult.test_date.asc(), TestResult.id.asc())
    ).all()

    if len(tests) < 2:
        return 7

    first = tests[0].percentage
    latest = tests[-1].percentage
    diff = latest - first

    if diff >= 8:
        return 10
    if diff >= 3:
        return 8
    if diff >= 0:
        return 7
    if diff >= -5:
        return 5
    return 3


def calculate_student_rating(db: Session, student_id: int) -> RatingResult:
    student = db.get(Student, student_id)
    if not student:
        raise ValueError(f"Student with id={student_id} not found")

    attendance_score = calculate_attendance_score(db, student_id)
    test_score = calculate_test_score(db, student_id)
    activity_score = calculate_activity_score(db, student_id)
    discipline_score = calculate_discipline_score(db, student_id)
    homework_score = calculate_homework_score(db, student_id)
    development_score = calculate_development_score(db, student_id)

    total_score = sum(
        [
            attendance_score,
            test_score,
            activity_score,
            discipline_score,
            homework_score,
            development_score,
        ]
    )
    status_label = get_status_label(total_score)

    result = db.scalar(
        select(RatingResult).where(
            RatingResult.student_id == student_id,
            RatingResult.period_name == PERIOD_NAME,
        )
    )

    if not result:
        result = RatingResult(
            student_id=student.id, group_id=student.group_id, period_name=PERIOD_NAME
        )
        db.add(result)

    result.attendance_score = attendance_score
    result.test_score = test_score
    result.activity_score = activity_score
    result.discipline_score = discipline_score
    result.homework_score = homework_score
    result.development_score = development_score
    result.total_score = total_score
    result.status_label = status_label
    result.calculated_at = datetime.now(timezone.utc)

    db.flush()
    return result


def recalculate_group_ratings(db: Session, group_id: int) -> list[RatingResult]:
    students = db.scalars(select(Student).where(Student.group_id == group_id)).all()
    results = [calculate_student_rating(db, student.id) for student in students]

    results.sort(key=lambda r: r.total_score, reverse=True)
    for index, result in enumerate(results, start=1):
        result.rank = index

    db.flush()
    return results


def recalculate_all_ratings(db: Session) -> None:
    group_ids = db.scalars(select(Group.id)).all()
    for group_id in group_ids:
        recalculate_group_ratings(db, group_id)
    db.commit()


def get_latest_rating(db: Session, student_id: int) -> RatingResult:
    result = db.scalar(
        select(RatingResult)
        .where(RatingResult.student_id == student_id)
        .order_by(RatingResult.calculated_at.desc())
    )
    if result:
        return result

    result = calculate_student_rating(db, student_id)
    recalculate_group_ratings(db, result.group_id)
    db.commit()
    db.refresh(result)
    return result


def get_group_top(
    db: Session, group_id: int | None = None, limit: int = 10
) -> list[RatingResult]:
    stmt = select(RatingResult).order_by(RatingResult.total_score.desc()).limit(limit)
    if group_id:
        stmt = (
            select(RatingResult)
            .where(RatingResult.group_id == group_id)
            .order_by(RatingResult.total_score.desc())
            .limit(limit)
        )
    return list(db.scalars(stmt).all())


def add_test_result(
    db: Session,
    student_id: int,
    subject_id: int,
    percentage: int,
    comment: str | None = None,
    test_date: date | None = None,
) -> TestResult:
    student = db.get(Student, student_id)
    if not student:
        raise ValueError("Student not found")

    subject = db.get(Subject, subject_id)
    if not subject:
        raise ValueError("Subject not found")

    percentage = clamp(percentage, 0, 100)
    result = TestResult(
        student_id=student.id,
        group_id=student.group_id,
        subject_id=subject.id,
        test_date=test_date or date.today(),
        percentage=percentage,
        score=calculate_test_score_from_percentage(percentage),
        comment=comment,
        created_by="Teacher desk",
    )
    db.add(result)
    db.flush()
    recalculate_group_ratings(db, student.group_id)
    db.commit()
    db.refresh(result)
    logger.info("Recorded test result for student_id=%s percentage=%s", student.id, percentage)
    return result


def add_attendance(
    db: Session,
    student_id: int,
    status: str,
    comment: str | None = None,
    lesson_date: date | None = None,
) -> Attendance:
    student = db.get(Student, student_id)
    if not student:
        raise ValueError("Student not found")
    if status not in VALID_ATTENDANCE:
        raise ValueError("Invalid attendance status")

    status_score = {"present": 3, "late": 2, "excused": 2, "absent": 0}[status]
    row = Attendance(
        student_id=student.id,
        group_id=student.group_id,
        lesson_date=lesson_date or date.today(),
        status=status,
        score=status_score,
        comment=comment,
        created_by="Teacher desk",
    )
    db.add(row)
    db.flush()
    recalculate_group_ratings(db, student.group_id)
    db.commit()
    db.refresh(row)
    logger.info("Recorded attendance for student_id=%s status=%s", student.id, status)
    return row


def add_homework(
    db: Session,
    student_id: int,
    subject_id: int,
    status: str,
    comment: str | None = None,
) -> HomeworkRecord:
    student = db.get(Student, student_id)
    if not student:
        raise ValueError("Student not found")

    subject = db.get(Subject, subject_id)
    if not subject:
        raise ValueError("Subject not found")
    if status not in VALID_HOMEWORK:
        raise ValueError("Invalid homework status")

    score_by_status = {"done": 10, "partial": 6, "not_done": 0}
    row = HomeworkRecord(
        student_id=student.id,
        group_id=student.group_id,
        subject_id=subject.id,
        homework_date=date.today(),
        status=status,
        score=score_by_status[status],
        comment=comment,
    )
    db.add(row)
    db.flush()
    recalculate_group_ratings(db, student.group_id)
    db.commit()
    db.refresh(row)
    logger.info("Recorded homework for student_id=%s status=%s", student.id, status)
    return row


def create_debt(
    db: Session,
    student_id: int,
    amount: Decimal,
    due_date: date,
    comment: str | None = None,
) -> Debt:
    student = db.get(Student, student_id)
    if not student:
        raise ValueError("Student not found")
    if amount <= 0:
        raise ValueError("Debt amount must be greater than zero")

    row = Debt(
        student_id=student.id,
        amount=amount,
        due_date=due_date,
        status="unpaid",
        comment=comment,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    logger.info("Created debt for student_id=%s amount=%s", student.id, amount)
    return row


def mark_debt_paid(db: Session, debt_id: int) -> Debt:
    row = db.get(Debt, debt_id)
    if not row:
        raise ValueError("Debt not found")
    row.status = "paid"
    db.commit()
    db.refresh(row)
    logger.info("Marked debt_id=%s as paid", debt_id)
    return row


def get_dashboard_stats(db: Session) -> dict[str, int | float | Decimal]:
    students_count = db.scalar(select(func.count(Student.id))) or 0
    groups_count = db.scalar(select(func.count(Group.id))) or 0
    unpaid_debt = db.scalar(
        select(func.coalesce(func.sum(Debt.amount), 0)).where(Debt.status != "paid")
    ) or Decimal("0")
    avg_rating = db.scalar(select(func.avg(RatingResult.total_score))) or 0
    overdue_count = db.scalar(
        select(func.count(Debt.id)).where(Debt.status == "overdue")
    ) or 0
    return {
        "students_count": students_count,
        "groups_count": groups_count,
        "unpaid_debt": unpaid_debt,
        "avg_rating": round(float(avg_rating), 1),
        "overdue_count": overdue_count,
    }


def get_subject_by_name(db: Session, name: str) -> Subject | None:
    return db.scalar(select(Subject).where(Subject.name == name))


def search_students(db: Session, query: str | None = None) -> list[Student]:
    stmt = select(Student).order_by(Student.full_name)
    if query:
        like = f"%{query.strip()}%"
        stmt = stmt.where(
            Student.full_name.ilike(like) | Student.student_code.ilike(like)
        )
    return list(db.scalars(stmt).all())
